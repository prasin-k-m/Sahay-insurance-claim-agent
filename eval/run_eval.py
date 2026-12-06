"""Evaluation. Measures how well the rule checks find the problems that were deliberately
planted in the synthetic cases.

  python -m eval.run_eval            # rule checks (no AI, no key needed)  -> eval/results.md
  python -m eval.run_eval --live N   # ALSO test the AI reading on N cases (needs a Gemini key)
                                     #                                      -> eval/results_live.md

Honest note: the expected answers come from the data generator, which knows what it planted.
This catches bugs in the rules and shows the numbers, but it is not proof that real policies
will behave the same way. See docs/limitations.md.
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sahay.rules import normalize, overall_verdict, run_all_checks  # noqa: E402
from sahay.schemas import ClaimFacts, PolicyTerms  # noqa: E402

CASES_FILE = ROOT / "eval" / "cases.jsonl"
# Which check each planted defect should trip, and the status it should get.
DEFECT_CHECK = {
    "policy_not_active": "policy_active",
    "initial_waiting": "initial_waiting",
    "specified_illness": "specified_illness",
    "notice_late": "notice",
    "notice_missing": "notice",
    "missing_document": "documents",
    "name_spelling": "member_covered",
    "not_insured_member": "member_covered",
    "amount_exceeds": "amount",
    "room_rent_exceeds": "room_rent",
    "excluded_treatment": "exclusions",
}


def load_cases() -> list[dict]:
    return [
        json.loads(line) for line in CASES_FILE.read_text(encoding="utf-8").splitlines() if line
    ]


def evaluate() -> dict:
    cases = load_cases()
    check_total = check_correct = 0
    defect_hits: dict[str, list[bool]] = defaultdict(list)
    verdict_correct = 0
    defect_cases = false_all_clear = clean_cases = false_alarm = 0
    mismatches = []
    for case in cases:
        policy = PolicyTerms.model_validate(case["policy"])
        claim = ClaimFacts.model_validate(case["claim"])
        results = run_all_checks(policy, claim)
        actual = {r.check_id: r.status for r in results}
        verdict = overall_verdict(results)
        for check_id, want in case["expected"].items():
            check_total += 1
            check_correct += actual[check_id] == want
            if actual[check_id] != want:
                mismatches.append((case["case_id"], check_id, want, actual[check_id]))
        for defect in case["defects"]:
            check_id = DEFECT_CHECK[defect]
            defect_hits[defect].append(actual[check_id] == case["expected"][check_id])
        verdict_correct += verdict == case["expected_verdict"]
        if case["defects"]:
            defect_cases += 1
            false_all_clear += verdict == "ready"
        else:
            clean_cases += 1
            false_alarm += verdict != "ready"
    return {
        "cases": len(cases),
        "check_total": check_total,
        "check_correct": check_correct,
        "verdict_correct": verdict_correct,
        "defect_cases": defect_cases,
        "false_all_clear": false_all_clear,
        "clean_cases": clean_cases,
        "false_alarm": false_alarm,
        "defect_hits": dict(defect_hits),
        "mismatches": mismatches,
    }


def render(m: dict) -> str:
    pct = lambda a, b: f"{100 * a / b:.1f}%" if b else "n/a"  # noqa: E731
    lines = [
        "# Evaluation results: rule checks",
        "",
        f"Synthetic cases: **{m['cases']}** ({m['defect_cases']} with planted defects, "
        f"{m['clean_cases']} clean).",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Individual checks correct | {m['check_correct']}/{m['check_total']} "
        f"({pct(m['check_correct'], m['check_total'])}) |",
        f"| Overall verdict correct | {m['verdict_correct']}/{m['cases']} "
        f"({pct(m['verdict_correct'], m['cases'])}) |",
        f"| **False all-clear** (a case with a defect was marked ready) | "
        f"{m['false_all_clear']}/{m['defect_cases']} ({pct(m['false_all_clear'], m['defect_cases'])}) |",  # noqa: E501
        f"| False alarm (a clean case was not marked ready) | "
        f"{m['false_alarm']}/{m['clean_cases']} ({pct(m['false_alarm'], m['clean_cases'])}) |",
        "",
        "## Detection by defect type",
        "",
        "| Planted defect | Cases | Detected correctly |",
        "|---|---|---|",
    ]
    for defect, hits in sorted(m["defect_hits"].items()):
        lines.append(f"| {defect} | {len(hits)} | {sum(hits)}/{len(hits)} |")
    if m["mismatches"]:
        lines += ["", "## Mismatches", ""] + [
            f"- {c}: {k} expected {w}, got {g}" for c, k, w, g in m["mismatches"]
        ]
    return "\n".join(lines) + "\n"


# ---------- live: how well does the AI READ the documents? ----------
def run_live(limit: int, pause: float = 6.0) -> str:
    """Needs a Gemini key. Pauses between calls to stay inside free-tier rate limits."""
    from sahay.extraction import extract_claim_facts, extract_policy_terms

    rows, field_hits = [], defaultdict(list)
    policies_done = set()
    for case in load_cases()[:limit]:
        docs_dir = ROOT / "data" / "synthetic" / "claims" / case["case_id"]
        docs = {
            p.stem.replace("_", " "): p.read_text(encoding="utf-8")
            for p in sorted(docs_dir.glob("*.txt"))
        }
        want = ClaimFacts.model_validate(case["claim"])
        try:
            got = extract_claim_facts(docs)
        except Exception as error:  # record the failure and carry on
            rows.append(f"- {case['case_id']}: FAILED ({str(error)[:80]})")
            continue
        finally:
            time.sleep(pause)
        checks = {
            "patient_name": normalize(got.patient_name) == normalize(want.patient_name),
            "diagnosis": normalize(want.diagnosis) in normalize(got.diagnosis)
            or normalize(got.diagnosis) in normalize(want.diagnosis),
            "admission_datetime": got.admission_datetime.date() == want.admission_datetime.date(),
            "is_emergency": got.is_emergency == want.is_emergency,
            "is_accident": got.is_accident == want.is_accident,
            "amount": got.total_amount_claimed == want.total_amount_claimed,
            "notified_present": (got.insurer_notified_datetime is None)
            == (want.insurer_notified_datetime is None),
        }
        for name, ok in checks.items():
            field_hits[name].append(ok)
        if case["policy_id"] not in policies_done:
            policies_done.add(case["policy_id"])
            text = (
                ROOT / "data" / "synthetic" / "policies" / f"{case['policy_id']}.txt"
            ).read_text(encoding="utf-8")
            try:
                terms = extract_policy_terms(text)
                want_p = PolicyTerms.model_validate(case["policy"])
                for name in (
                    "sum_insured",
                    "initial_waiting_days",
                    "notice_deadline_hours",
                    "specified_illness_waiting_months",
                    "room_rent_limit_per_day",
                ):
                    field_hits[f"policy.{name}"].append(
                        getattr(terms, name) == getattr(want_p, name)
                    )
                field_hits["policy.dates"].append(
                    (terms.policy_start, terms.policy_end)
                    == (want_p.policy_start, want_p.policy_end)
                )
            except Exception as error:
                rows.append(f"- policy {case['policy_id']}: FAILED ({str(error)[:80]})")
            time.sleep(pause)
    lines = [
        "# Evaluation results: AI document reading (live)",
        "",
        f"Cases tried: {limit}",
        "",
        "| Field | Correct |",
        "|---|---|",
    ]
    for name, hits in sorted(field_hits.items()):
        lines.append(f"| {name} | {sum(hits)}/{len(hits)} |")
    return "\n".join(lines + [""] + rows) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", type=int, metavar="N", help="also test AI reading on N cases")
    args = parser.parse_args()
    metrics = evaluate()
    text = render(metrics)
    (ROOT / "eval" / "results.md").write_text(text, encoding="utf-8")
    print(text)
    if args.live:
        live = run_live(args.live)
        (ROOT / "eval" / "results_live.md").write_text(live, encoding="utf-8")
        print(live)
    return 1 if metrics["mismatches"] or metrics["false_all_clear"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
