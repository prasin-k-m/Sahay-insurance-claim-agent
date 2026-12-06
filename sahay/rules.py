"""The claim checks. Plain Python: no AI is involved, so every result is repeatable and testable.

Status meaning:
  fail          - something that will block the claim (missing document, policy not active, ...)
  needs_review  - something that may reduce or delay the claim, or that a person must confirm
  pass          - nothing found
"""

import calendar
import re
from datetime import date
from difflib import SequenceMatcher

from sahay.schemas import CheckResult, ClaimFacts, PolicyTerms, Verdict

NAME_SIMILARITY_THRESHOLD = 0.85


def normalize(text: str) -> str:
    """Lowercase and keep only letters and digits, so 'Asha  Nair.' == 'asha nair'."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def add_months(start: date, months: int) -> date:
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def _fmt(d: date) -> str:
    return d.strftime("%d %b %Y")


def check_policy_active(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    admission = claim.admission_datetime.date()
    clause = policy.clause_for("policy_period")
    evidence = {
        "admission": _fmt(admission),
        "policy_start": _fmt(policy.policy_start),
        "policy_end": _fmt(policy.policy_end),
    }
    if policy.policy_start <= admission <= policy.policy_end:
        return CheckResult(
            check_id="policy_active",
            title="Policy active on admission date",
            status="pass",
            message_en=f"The policy was active on the admission date ({_fmt(admission)}).",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="policy_active",
        title="Policy active on admission date",
        status="fail",
        message_en=(
            f"The admission date ({_fmt(admission)}) is outside the policy period "
            f"({_fmt(policy.policy_start)} to {_fmt(policy.policy_end)})."
        ),
        fix_en="Check the admission date and the policy period. If the policy was renewed, "
        "attach the renewed policy.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_member_covered(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    clause = policy.clause_for("member")
    patient = normalize(claim.patient_name)
    members = {normalize(m): m for m in policy.insured_members}
    evidence = {"patient": claim.patient_name, "insured_members": ", ".join(policy.insured_members)}
    if patient in members:
        return CheckResult(
            check_id="member_covered",
            title="Patient is an insured member",
            status="pass",
            message_en=f"{claim.patient_name} is an insured member of the policy.",
            clause_ref=clause,
            evidence=evidence,
        )
    best_name, best_score = None, 0.0
    for key, original in members.items():
        score = SequenceMatcher(None, patient, key).ratio()
        if score > best_score:
            best_name, best_score = original, score
    if best_name and best_score >= NAME_SIMILARITY_THRESHOLD:
        return CheckResult(
            check_id="member_covered",
            title="Patient is an insured member",
            status="needs_review",
            message_en=(
                f"The patient name '{claim.patient_name}' is spelled differently from the "
                f"insured member '{best_name}' on the policy."
            ),
            fix_en="Make sure the name is spelled the same way on the bill, the discharge "
            "summary and the policy, or attach a name correction letter.",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="member_covered",
        title="Patient is an insured member",
        status="fail",
        message_en=f"'{claim.patient_name}' is not listed as an insured member on this policy.",
        fix_en="Check that the right policy is being used for this patient.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_initial_waiting(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    clause = policy.clause_for("initial_waiting")
    admission = claim.admission_datetime.date()
    days_in = (admission - policy.policy_start).days
    evidence = {
        "days_since_policy_start": str(days_in),
        "initial_waiting_days": str(policy.initial_waiting_days),
    }
    if claim.is_accident:
        return CheckResult(
            check_id="initial_waiting",
            title="Initial waiting period",
            status="pass",
            message_en="This is an accident claim, so the initial waiting period does not apply "
            "(as stated in the policy).",
            clause_ref=clause,
            evidence=evidence,
        )
    if days_in < policy.initial_waiting_days:
        return CheckResult(
            check_id="initial_waiting",
            title="Initial waiting period",
            status="fail",
            message_en=(
                f"The patient was admitted {days_in} days after the policy started, but the "
                f"initial waiting period is {policy.initial_waiting_days} days."
            ),
            fix_en="Claims for illness are not payable in the initial waiting period. Ask the "
            "insurer if any exception applies.",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="initial_waiting",
        title="Initial waiting period",
        status="pass",
        message_en=f"The initial waiting period of {policy.initial_waiting_days} days has passed.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_specified_illness(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    clause = policy.clause_for("specified_illness")
    diagnosis = normalize(claim.diagnosis)
    admission = claim.admission_datetime.date()
    match = next(
        (i for i in policy.specified_illnesses if normalize(i) and normalize(i) in diagnosis), None
    )
    evidence = {"diagnosis": claim.diagnosis}
    if match is None:
        return CheckResult(
            check_id="specified_illness",
            title="Waiting period for listed illnesses",
            status="pass",
            message_en="The diagnosis is not one of the illnesses with a longer waiting period.",
            clause_ref=clause,
            evidence=evidence,
        )
    ends = add_months(policy.policy_start, policy.specified_illness_waiting_months)
    evidence["waiting_ends"] = _fmt(ends)
    if admission < ends:
        return CheckResult(
            check_id="specified_illness",
            title="Waiting period for listed illnesses",
            status="fail",
            message_en=(
                f"'{match}' has a waiting period of {policy.specified_illness_waiting_months} "
                f"months from the policy start. It ends on {_fmt(ends)}, but the patient was "
                f"admitted on {_fmt(admission)}."
            ),
            fix_en="This claim is likely not payable yet. Check the clause and ask the insurer "
            "before submitting.",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="specified_illness",
        title="Waiting period for listed illnesses",
        status="pass",
        message_en=f"'{match}' has a waiting period, and it ended on {_fmt(ends)}.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_notice(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    clause = policy.clause_for("notice")
    limit = policy.notice_deadline_hours
    title = "Insurer informed in time"
    notified = claim.insurer_notified_datetime
    if notified is None:
        return CheckResult(
            check_id="notice",
            title=title,
            status="needs_review",
            message_en="No date or time of informing the insurer was found in the documents.",
            fix_en="Find out when the insurer was informed (call record, email or SMS) and add it "
            "to the claim.",
            clause_ref=clause,
        )
    admission = claim.admission_datetime
    hours_after = (notified - admission).total_seconds() / 3600
    evidence = {
        "admission": admission.strftime("%d %b %Y %H:%M"),
        "insurer_informed": notified.strftime("%d %b %Y %H:%M"),
        "deadline_hours": str(limit),
    }
    if claim.is_emergency:
        if hours_after <= limit:
            return CheckResult(
                check_id="notice",
                title=title,
                status="pass",
                message_en=f"The insurer was informed within {limit} hours of the emergency "
                "admission.",
                clause_ref=clause,
                evidence=evidence,
            )
        return CheckResult(
            check_id="notice",
            title=title,
            status="fail",
            message_en=(
                f"The insurer was informed about {hours_after:.0f} hours after the emergency "
                f"admission, but the policy allows {limit} hours."
            ),
            fix_en="Late notice can lead to rejection. Add the reason for the delay and ask the "
            "insurer whether it can be accepted.",
            clause_ref=clause,
            evidence=evidence,
        )
    hours_before = -hours_after
    if hours_before >= limit:
        return CheckResult(
            check_id="notice",
            title=title,
            status="pass",
            message_en=f"The insurer was informed at least {limit} hours before the planned "
            "admission.",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="notice",
        title=title,
        status="fail",
        message_en=(
            f"For a planned admission the insurer must be informed at least {limit} hours "
            f"before. It was informed about {max(hours_before, 0):.0f} hours before."
        ),
        fix_en="Add the reason for the short notice and ask the insurer whether it can be "
        "accepted.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_amount(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    clause = policy.clause_for("sum_insured")
    evidence = {
        "claimed": f"Rs {claim.total_amount_claimed:,}",
        "sum_insured": f"Rs {policy.sum_insured:,}",
    }
    if claim.total_amount_claimed <= policy.sum_insured:
        return CheckResult(
            check_id="amount",
            title="Claim within sum insured",
            status="pass",
            message_en="The claimed amount is within the sum insured.",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="amount",
        title="Claim within sum insured",
        status="needs_review",
        message_en=(
            f"The claimed amount (Rs {claim.total_amount_claimed:,}) is more than the sum "
            f"insured (Rs {policy.sum_insured:,}). Only up to the sum insured can be paid."
        ),
        fix_en="Check whether other cover or a top-up applies to the remaining amount.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_room_rent(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    clause = policy.clause_for("room_rent")
    limit, rent = policy.room_rent_limit_per_day, claim.room_rent_per_day
    title = "Room rent within the limit"
    if limit is None:
        return CheckResult(
            check_id="room_rent",
            title=title,
            status="pass",
            message_en="The policy has no daily room rent limit.",
            clause_ref=clause,
        )
    if rent is None:
        return CheckResult(
            check_id="room_rent",
            title=title,
            status="pass",
            message_en="No room rent was found on the bill, so there is nothing to check.",
            clause_ref=clause,
        )
    evidence = {"room_rent_per_day": f"Rs {rent:,}", "limit_per_day": f"Rs {limit:,}"}
    if rent <= limit:
        return CheckResult(
            check_id="room_rent",
            title=title,
            status="pass",
            message_en=f"The room rent (Rs {rent:,} per day) is within the limit of "
            f"Rs {limit:,} per day.",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="room_rent",
        title=title,
        status="needs_review",
        message_en=(
            f"The room rent (Rs {rent:,} per day) is above the policy limit (Rs {limit:,} per "
            "day). The insurer may reduce the payment."
        ),
        fix_en="Expect a deduction. Ask the insurer how the reduction is calculated.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_documents(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    clause = policy.clause_for("documents")
    provided = [normalize(d) for d in claim.documents_provided]
    missing = [
        req for req in policy.required_documents if not any(normalize(req) in p for p in provided)
    ]
    evidence = {
        "required": ", ".join(policy.required_documents),
        "provided": ", ".join(claim.documents_provided) or "none",
    }
    if not missing:
        return CheckResult(
            check_id="documents",
            title="Required documents attached",
            status="pass",
            message_en="All documents required by the policy are attached.",
            clause_ref=clause,
            evidence=evidence,
        )
    return CheckResult(
        check_id="documents",
        title="Required documents attached",
        status="fail",
        message_en="Missing required document(s): " + ", ".join(missing) + ".",
        fix_en="Get the missing document(s) and add them before submitting.",
        clause_ref=clause,
        evidence=evidence,
    )


def check_exclusions(policy: PolicyTerms, claim: ClaimFacts) -> CheckResult:
    diagnosis = normalize(claim.diagnosis)
    hit = next(
        (e for e in policy.exclusions if normalize(e.name) and normalize(e.name) in diagnosis), None
    )
    title = "Treatment not excluded"
    if hit is None:
        return CheckResult(
            check_id="exclusions",
            title=title,
            status="pass",
            message_en="The diagnosis does not match any excluded treatment in the policy.",
            evidence={"diagnosis": claim.diagnosis},
        )
    return CheckResult(
        check_id="exclusions",
        title=title,
        status="needs_review",
        message_en=f"The diagnosis may fall under the excluded treatment '{hit.name}' "
        f"(clause {hit.clause}).",
        fix_en="Read the clause and ask the insurer before submitting. Sahay cannot decide this.",
        clause_ref=hit.clause,
        evidence={"diagnosis": claim.diagnosis},
    )


ALL_CHECKS = [
    check_policy_active,
    check_member_covered,
    check_initial_waiting,
    check_specified_illness,
    check_notice,
    check_amount,
    check_room_rent,
    check_documents,
    check_exclusions,
]


def run_all_checks(policy: PolicyTerms, claim: ClaimFacts) -> list[CheckResult]:
    return [check(policy, claim) for check in ALL_CHECKS]


def overall_verdict(results: list[CheckResult]) -> Verdict:
    if any(r.status == "fail" for r in results):
        return "needs_fixes"
    if any(r.status == "needs_review" for r in results):
        return "needs_review"
    return "ready"
