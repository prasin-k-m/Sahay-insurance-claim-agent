"""Builds the claim packet. It is always a DRAFT. There is deliberately no function here (or
anywhere in the project) that sends a claim to an insurer."""

from datetime import datetime, timezone

from sahay.rules import overall_verdict
from sahay.schemas import CaseFile, CheckResult, ClaimPacket

ICON = {"pass": "GREEN", "fail": "RED", "needs_review": "AMBER"}
VERDICT_TEXT = {
    "ready": "No problems found. The claim looks ready to submit.",
    "needs_review": "No blocking problems, but some points need a person to confirm.",
    "needs_fixes": "Problems found that could block the claim. Fix these before submitting.",
}


def explain_deterministic(results: list[CheckResult]) -> str:
    """A plain summary written by code, used when the AI model is unavailable."""
    verdict = overall_verdict(results)
    lines = [VERDICT_TEXT[verdict]]
    for status, heading in (("fail", "To fix"), ("needs_review", "To confirm")):
        items = [r for r in results if r.status == status]
        if items:
            lines.append(f"{heading}:")
            for r in items:
                clause = f" (clause {r.clause_ref})" if r.clause_ref else ""
                lines.append(f"- {r.message_en}{clause} {r.fix_en or ''}".strip())
    ok = [r for r in results if r.status == "pass"]
    if ok:
        lines.append(f"{len(ok)} check(s) passed.")
    lines.append("Nothing is sent to the insurer until you approve.")
    return "\n".join(lines)


def build_packet(case: CaseFile, results: list[CheckResult]) -> ClaimPacket:
    verdict = overall_verdict(results)
    p, c = case.policy, case.claim
    md = [
        "# Claim packet (DRAFT, NOT SUBMITTED)",
        "",
        "Prepared by Sahay. Sahay never sends a claim. A person must review and submit it.",
        "",
        "## Case summary",
        f"- Policy: {p.policy_number} ({p.insurer_name}), {p.policy_start} to {p.policy_end}",
        f"- Policyholder: {p.policyholder_name}",
        f"- Patient: {c.patient_name}",
        f"- Hospital: {c.hospital_name}",
        f"- Diagnosis: {c.diagnosis}",
        f"- Admitted: {c.admission_datetime:%d %b %Y %H:%M}, discharged {c.discharge_date:%d %b %Y}",  # noqa: E501
        f"- Amount claimed: Rs {c.total_amount_claimed:,}",
        "",
        f"## Result: {verdict.replace('_', ' ').upper()}",
        VERDICT_TEXT[verdict],
        "",
        "## Checks",
        "| Check | Result | Details | Clause |",
        "|---|---|---|---|",
    ]
    for r in results:
        md.append(f"| {r.title} | {ICON[r.status]} | {r.message_en} | {r.clause_ref or '-'} |")
    todo = [r for r in results if r.status != "pass"]
    md += ["", "## What to do before submitting"]
    md += [f"- {r.fix_en}" for r in todo if r.fix_en] or ["- Nothing to fix."]
    md += ["", "## Documents attached"] + [f"- {d}" for d in c.documents_provided]
    md += [
        "",
        "## Draft cover note to the insurer",
        f"To: {p.insurer_name}",
        f"Subject: Claim under policy {p.policy_number} for {c.patient_name}",
        "",
        f"I am submitting a claim for {c.patient_name}, admitted to {c.hospital_name} on "
        f"{c.admission_datetime:%d %b %Y} with {c.diagnosis}. The amount claimed is "
        f"Rs {c.total_amount_claimed:,}. The documents listed above are attached. "
        "Please confirm receipt and tell me if anything else is needed.",
        "",
        f"Regards,\n{p.policyholder_name}",
    ]
    return ClaimPacket(case_id=case.case_id, verdict=verdict, markdown="\n".join(md))


class ApprovalError(Exception):
    pass


def approve_packet(packet: ClaimPacket, acknowledge_risks: bool = False) -> ClaimPacket:
    """Human approval step. A packet with red items needs the person to explicitly accept the
    risk. Approval only marks the packet; it still has to be submitted by the person."""
    if packet.verdict == "needs_fixes" and not acknowledge_risks:
        raise ApprovalError("This packet has problems. Fix them or explicitly accept the risk.")
    return packet.model_copy(update={"approved": True, "approved_at": datetime.now(timezone.utc)})
