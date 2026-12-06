"""MCP server exposing the claim checks as tools the agent can call.

Design choices (these are the project's guardrails):
- Tools take only a case_id. The data is read from disk, so the model cannot change it.
- The checks are plain Python from rules.py, not AI.
- There is NO tool that submits a claim. The agent cannot send anything.
- Every call is written to the audit log.

Run directly for a manual test:  python -m sahay.mcp_server
"""

import json

from fastmcp import FastMCP

from sahay.audit import log_event
from sahay.cases import CaseNotFound, load_case
from sahay.packet import build_packet
from sahay.rules import normalize, overall_verdict, run_all_checks

mcp = FastMCP("sahay-rules")


@mcp.tool
def list_missing_documents(case_id: str) -> str:
    """List which documents required by the policy are missing from the claim."""
    try:
        case = load_case(case_id)
    except CaseNotFound as error:
        return json.dumps({"error": str(error)})
    provided = [normalize(d) for d in case.claim.documents_provided]
    missing = [
        r for r in case.policy.required_documents if not any(normalize(r) in p for p in provided)
    ]
    log_event("tool_list_missing_documents", case_id=case_id, missing=missing)
    return json.dumps({"case_id": case_id, "missing_documents": missing})


@mcp.tool
def run_checks(case_id: str) -> str:
    """Run every claim check against the policy terms. Returns the overall verdict and one
    result per check (pass, fail or needs_review) with the policy clause and a fix."""
    try:
        case = load_case(case_id)
    except CaseNotFound as error:
        return json.dumps({"error": str(error)})
    results = run_all_checks(case.policy, case.claim)
    verdict = overall_verdict(results)
    log_event(
        "tool_run_checks",
        case_id=case_id,
        verdict=verdict,
        statuses={r.check_id: r.status for r in results},
    )
    return json.dumps(
        {"case_id": case_id, "verdict": verdict, "results": [r.model_dump() for r in results]},
        ensure_ascii=False,
    )


@mcp.tool
def draft_packet(case_id: str) -> str:
    """Prepare the claim packet as a DRAFT (summary, checklist, fix list, cover note).
    This does not send anything anywhere."""
    try:
        case = load_case(case_id)
    except CaseNotFound as error:
        return json.dumps({"error": str(error)})
    packet = build_packet(case, run_all_checks(case.policy, case.claim))
    log_event("tool_draft_packet", case_id=case_id, verdict=packet.verdict)
    return packet.markdown


if __name__ == "__main__":
    mcp.run(show_banner=False)  # stdio transport
