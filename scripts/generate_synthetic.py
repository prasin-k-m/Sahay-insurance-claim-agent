"""Generates ALL synthetic data: two policies (text and PDF), claim documents, and the labelled
evaluation cases in eval/cases.jsonl. Every name, number and document is invented.
Re-running gives the same output (fixed random seed).

Run:  python scripts/generate_synthetic.py
"""

import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sahay.rules import normalize  # noqa: E402
from sahay.schemas import ClaimFacts, PolicyTerms  # noqa: E402

SYNTHETIC = ROOT / "data" / "synthetic"
CHECK_IDS = [
    "policy_active",
    "member_covered",
    "initial_waiting",
    "specified_illness",
    "notice",
    "amount",
    "room_rent",
    "documents",
    "exclusions",
]

POLICIES = {
    "policy_a": dict(
        policy_number="SYN-A-1001",
        insurer_name="Demo Insurer Ltd",
        policyholder_name="Asha Nair",
        insured_members=["Asha Nair", "Gopalan Nair", "Meera Nair"],
        policy_start="2026-01-01",
        policy_end="2026-12-31",
        sum_insured=500000,
        initial_waiting_days=30,
        specified_illness_waiting_months=24,
        specified_illnesses=["cataract", "hernia", "kidney stone"],
        room_rent_limit_per_day=5000,
        notice_deadline_hours=48,
        required_documents=[
            "claim form",
            "hospital bill",
            "discharge summary",
            "doctor prescription",
            "ID proof",
        ],
        exclusions=[
            {"name": "cosmetic surgery", "clause": "4.3"},
            {"name": "dental treatment", "clause": "4.5"},
            {"name": "infertility treatment", "clause": "4.7"},
        ],
        clause_refs=[
            ("policy_period", "2.1"),
            ("member", "2.3"),
            ("sum_insured", "3.1"),
            ("room_rent", "3.4"),
            ("initial_waiting", "4.1"),
            ("specified_illness", "4.2"),
            ("notice", "6.1"),
            ("documents", "6.3"),
        ],
    ),
    "policy_b": dict(
        policy_number="SYN-B-2002",
        insurer_name="Sample Health Cover Ltd",
        policyholder_name="Rajesh Pillai",
        insured_members=["Rajesh Pillai", "Sunitha Pillai", "Arjun Pillai"],
        policy_start="2026-03-01",
        policy_end="2027-02-28",
        sum_insured=300000,
        initial_waiting_days=15,
        specified_illness_waiting_months=12,
        specified_illnesses=["cataract", "hernia"],
        room_rent_limit_per_day=None,
        notice_deadline_hours=24,
        required_documents=["claim form", "hospital bill", "discharge summary", "ID proof"],
        exclusions=[
            {"name": "cosmetic surgery", "clause": "5.1"},
            {"name": "obesity treatment", "clause": "5.4"},
        ],
        clause_refs=[
            ("policy_period", "3.1"),
            ("member", "3.2"),
            ("sum_insured", "4.1"),
            ("initial_waiting", "5.2"),
            ("specified_illness", "5.3"),
            ("notice", "7.1"),
            ("documents", "7.4"),
        ],
    ),
}

CLEAN_DIAGNOSES = [
    "Viral pneumonia",
    "Acute appendicitis",
    "Dengue fever",
    "Typhoid fever",
    "Acute gastroenteritis",
    "Urinary tract infection with fever",
]
OUTSIDERS = ["Rahul Menon", "Divya Krishnan", "Suresh Varma", "Lakshmi Iyer"]
HOSPITALS = ["Demo Care Hospital", "Sample City Hospital", "Test Mission Hospital"]


def to_policy(raw: dict) -> PolicyTerms:
    data = dict(raw)
    data["clause_refs"] = [{"term": t, "clause": c} for t, c in raw["clause_refs"]]
    return PolicyTerms(**data)


def render_policy_text(raw: dict) -> str:
    refs = dict(raw["clause_refs"])
    limit = raw["room_rent_limit_per_day"]
    lines = [
        "HEALTH INSURANCE POLICY (SYNTHETIC DOCUMENT FOR TESTING ONLY)",
        f"Insurer: {raw['insurer_name']}",
        f"Policy number: {raw['policy_number']}",
        f"Policyholder: {raw['policyholder_name']}",
        "",
        f"Clause {refs['policy_period']} Policy period: from {raw['policy_start']} to "
        f"{raw['policy_end']} (both dates included).",
        f"Clause {refs['member']} Insured members: " + "; ".join(raw["insured_members"]) + ".",
        f"Clause {refs['sum_insured']} Sum insured: Rs {raw['sum_insured']} for the policy year.",
    ]
    if limit:
        lines.append(f"Clause {refs['room_rent']} Room rent: limited to Rs {limit} per day.")
    else:
        lines.append("Room rent: there is no daily room rent limit under this policy.")
    lines += [
        f"Clause {refs['initial_waiting']} Initial waiting period: {raw['initial_waiting_days']} "
        "days from the policy start date. It does not apply to accidents.",
        f"Clause {refs['specified_illness']} Waiting period for listed illnesses: "
        f"{raw['specified_illness_waiting_months']} months from the policy start date for: "
        + ", ".join(raw["specified_illnesses"])
        + ".",
    ]
    for ex in raw["exclusions"]:
        lines.append(f"Clause {ex['clause']} Exclusion: {ex['name']} is not covered.")
    lines += [
        f"Clause {refs['notice']} Notice of claim: for an emergency admission the insurer must be "
        f"informed within {raw['notice_deadline_hours']} hours of admission. For a planned "
        f"admission the insurer must be informed at least {raw['notice_deadline_hours']} hours "
        "before admission.",
        f"Clause {refs['documents']} Documents required with every claim: "
        + ", ".join(raw["required_documents"])
        + ".",
    ]
    return "\n".join(lines)


def write_policy_pdf(text: str, path: Path) -> None:
    from textwrap import wrap

    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for line in text.split("\n"):
        for piece in wrap(line, 95) or [""]:
            pdf.drawString(50, y, piece)
            y -= 16
            if y < 60:
                pdf.showPage()
                y = 800
    pdf.save()


def doc_texts(policy: dict, c: ClaimFacts) -> dict[str, str]:
    notified = (
        c.insurer_notified_datetime.strftime("%d %b %Y %H:%M")
        if c.insurer_notified_datetime
        else "not recorded"
    )
    kind = "Emergency" if c.is_emergency else "Planned"
    cause = "Accident" if c.is_accident else "Illness"
    rent = f"Room rent per day: Rs {c.room_rent_per_day}" if c.room_rent_per_day else "Room: none"
    adm = c.admission_datetime.strftime("%d %b %Y %H:%M")
    texts = {
        "claim form": (
            f"CLAIM FORM (SYNTHETIC)\nPolicy number: {policy['policy_number']}\n"
            f"Patient name: {c.patient_name}\nHospital: {c.hospital_name}\n"
            f"Diagnosis: {c.diagnosis}\nDate of admission: {adm}\nType of admission: {kind}\n"
            f"Cause: {cause}\nInsurer informed on: {notified}\n"
            f"Total amount claimed: Rs {c.total_amount_claimed}"
        ),
        "hospital bill": (
            f"HOSPITAL BILL (SYNTHETIC)\nHospital: {c.hospital_name}\nPatient: {c.patient_name}\n"
            f"Diagnosis: {c.diagnosis}\nAdmitted: {adm}\nDischarged: {c.discharge_date:%d %b %Y}\n"
            f"{rent}\nTotal bill amount: Rs {c.total_amount_claimed}"
        ),
        "discharge summary": (
            f"DISCHARGE SUMMARY (SYNTHETIC)\nHospital: {c.hospital_name}\n"
            f"Patient name: {c.patient_name}\nFinal diagnosis: {c.diagnosis}\n"
            f"Admission: {adm} ({kind})\nCause: {cause}\nDischarge date: {c.discharge_date:%d %b %Y}"  # noqa: E501
        ),
        "doctor prescription": f"PRESCRIPTION (SYNTHETIC)\nPatient: {c.patient_name}\n"
        f"Diagnosis: {c.diagnosis}\nMedicines as advised.",
        "ID proof": f"IDENTITY CARD (SYNTHETIC)\nName: {c.patient_name}",
    }
    return {k: v for k, v in texts.items() if k in c.documents_provided}


def base_claim(policy: dict, rng: random.Random) -> dict:
    start = date.fromisoformat(policy["policy_start"])
    emergency = rng.random() < 0.6
    admission = datetime.combine(
        start + timedelta(days=rng.randint(120, 280)), datetime.min.time()
    ) + timedelta(hours=rng.randint(7, 20))
    limit = policy["notice_deadline_hours"]
    if emergency:
        notified = admission + timedelta(hours=rng.randint(1, max(limit - 6, 2)))
    else:
        notified = admission - timedelta(hours=limit + rng.randint(24, 120))
    rent_limit = policy["room_rent_limit_per_day"]
    return dict(
        patient_name=rng.choice(policy["insured_members"]),
        hospital_name=rng.choice(HOSPITALS),
        diagnosis=rng.choice(CLEAN_DIAGNOSES),
        admission_datetime=admission,
        is_emergency=emergency,
        is_accident=False,
        insurer_notified_datetime=notified,
        total_amount_claimed=rng.randrange(40000, min(280000, policy["sum_insured"]), 500),
        room_rent_per_day=rng.randrange(2500, (rent_limit or 6000) - 200, 100),
        documents_provided=list(policy["required_documents"]),
    )


def finish(claim: dict, rng: random.Random) -> dict:
    claim["discharge_date"] = claim["admission_datetime"].date() + timedelta(days=rng.randint(2, 7))
    return claim


def set_admission(claim: dict, admission: datetime, policy: dict) -> None:
    """Move the admission and keep the insurer notice consistent with the new date."""
    old = claim["admission_datetime"]
    shift = admission - old
    claim["admission_datetime"] = admission
    if claim["insurer_notified_datetime"]:
        claim["insurer_notified_datetime"] += shift


# Each defect: (apply function, {check_id: expected_status})
def d_policy_not_active(c, p, rng):
    end = date.fromisoformat(p["policy_end"])
    set_admission(
        c,
        datetime.combine(end + timedelta(days=rng.randint(5, 60)), datetime.min.time())
        + timedelta(hours=10),
        p,
    )
    return {"policy_active": "fail"}


def d_initial_waiting(c, p, rng):
    start = date.fromisoformat(p["policy_start"])
    c["is_accident"] = False
    day = rng.randint(3, p["initial_waiting_days"] - 3)
    set_admission(
        c,
        datetime.combine(start + timedelta(days=day), datetime.min.time()) + timedelta(hours=9),
        p,
    )
    return {"initial_waiting": "fail"}


def d_specified_illness(c, p, rng):
    c["diagnosis"] = rng.choice(["Bilateral cataract surgery", "Inguinal hernia repair"])
    return {"specified_illness": "fail"}


def d_notice_late(c, p, rng):
    c["is_emergency"] = True
    c["insurer_notified_datetime"] = c["admission_datetime"] + timedelta(
        hours=p["notice_deadline_hours"] + rng.randint(6, 40)
    )
    return {"notice": "fail"}


def d_notice_missing(c, p, rng):
    c["insurer_notified_datetime"] = None
    return {"notice": "needs_review"}


def d_missing_document(c, p, rng):
    removable = [
        d
        for d in c["documents_provided"]
        if d in ("discharge summary", "doctor prescription", "ID proof")
    ]
    c["documents_provided"].remove(rng.choice(removable))
    return {"documents": "fail"}


def d_name_spelling(c, p, rng):
    name = c["patient_name"]
    i = rng.choice([k for k, ch in enumerate(name) if ch != " "])
    c["patient_name"] = name[:i] + name[i] + name[i:]
    assert normalize(c["patient_name"]) != normalize(name)
    return {"member_covered": "needs_review"}


def d_not_insured(c, p, rng):
    c["patient_name"] = rng.choice(OUTSIDERS)
    return {"member_covered": "fail"}


def d_amount_exceeds(c, p, rng):
    c["total_amount_claimed"] = p["sum_insured"] + rng.randrange(10000, 90000, 1000)
    return {"amount": "needs_review"}


def d_room_rent(c, p, rng):
    c["room_rent_per_day"] = p["room_rent_limit_per_day"] + rng.randrange(500, 3000, 100)
    return {"room_rent": "needs_review"}


def d_excluded(c, p, rng):
    ex = rng.choice(p["exclusions"])["name"]
    c["diagnosis"] = f"{ex.capitalize()} (elective)"
    c["is_emergency"] = False
    c["insurer_notified_datetime"] = c["admission_datetime"] - timedelta(
        hours=p["notice_deadline_hours"] + 48
    )
    return {"exclusions": "needs_review"}


DEFECTS = {
    "policy_not_active": d_policy_not_active,
    "initial_waiting": d_initial_waiting,
    "specified_illness": d_specified_illness,
    "notice_late": d_notice_late,
    "notice_missing": d_notice_missing,
    "missing_document": d_missing_document,
    "name_spelling": d_name_spelling,
    "not_insured_member": d_not_insured,
    "amount_exceeds": d_amount_exceeds,
    "room_rent_exceeds": d_room_rent,
    "excluded_treatment": d_excluded,
}
COMBOS = [
    ["missing_document", "notice_late"],
    ["name_spelling", "amount_exceeds", "excluded_treatment"],
]


def build_cases() -> list[dict]:
    rng = random.Random(2026)
    cases = []
    for pid, raw in POLICIES.items():
        scenarios: list[list[str]] = [[] for _ in range(5)] + [["accident_early"]]
        for name in DEFECTS:
            if name == "room_rent_exceeds" and not raw["room_rent_limit_per_day"]:
                continue
            scenarios += [[name], [name]]
        scenarios += COMBOS
        for n, scenario in enumerate(scenarios, start=1):
            c = base_claim(raw, rng)
            expected = {cid: "pass" for cid in CHECK_IDS}
            if scenario == ["accident_early"]:  # clean: waiting period does not apply to accidents
                c.update(
                    diagnosis="Fracture of leg after a road accident",
                    is_accident=True,
                    is_emergency=True,
                )
                start = date.fromisoformat(raw["policy_start"])
                set_admission(
                    c,
                    datetime.combine(start + timedelta(days=8), datetime.min.time())
                    + timedelta(hours=11),
                    raw,
                )
                c["insurer_notified_datetime"] = c["admission_datetime"] + timedelta(hours=3)
            else:
                for name in scenario:
                    expected.update(DEFECTS[name](c, raw, rng))
            finish(c, rng)
            claim = ClaimFacts(**c)
            policy = to_policy(raw)
            case_id = f"{pid}-{n:02d}"
            cases.append(
                {
                    "case_id": case_id,
                    "policy_id": pid,
                    "defects": [] if scenario == ["accident_early"] else scenario,
                    "note": "accident inside the initial waiting period (should pass)"
                    if scenario == ["accident_early"]
                    else "",
                    "policy": json.loads(policy.model_dump_json()),
                    "claim": json.loads(claim.model_dump_json()),
                    "expected": expected,
                    "expected_verdict": overall_verdict_from(expected),
                }
            )
            docs_dir = SYNTHETIC / "claims" / case_id
            docs_dir.mkdir(parents=True, exist_ok=True)
            for old in docs_dir.glob("*.txt"):
                old.unlink()
            for label, text in doc_texts(raw, claim).items():
                (docs_dir / f"{label.replace(' ', '_')}.txt").write_text(text, encoding="utf-8")
    return cases


def overall_verdict_from(expected: dict[str, str]) -> str:
    if "fail" in expected.values():
        return "needs_fixes"
    return "needs_review" if "needs_review" in expected.values() else "ready"


def main() -> None:
    (SYNTHETIC / "policies").mkdir(parents=True, exist_ok=True)
    for pid, raw in POLICIES.items():
        text = render_policy_text(raw)
        (SYNTHETIC / "policies" / f"{pid}.txt").write_text(text, encoding="utf-8")
        write_policy_pdf(text, SYNTHETIC / "policies" / f"{pid}.pdf")
        (SYNTHETIC / "policies" / f"{pid}.expected.json").write_text(
            to_policy(raw).model_dump_json(indent=2), encoding="utf-8"
        )
    cases = build_cases()
    with (ROOT / "eval" / "cases.jsonl").open("w", encoding="utf-8") as f:
        for case in cases:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"Wrote {len(cases)} cases to eval/cases.jsonl and documents to data/synthetic/")


if __name__ == "__main__":
    main()
