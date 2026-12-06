import pytest

from sahay import config
from sahay.cases import CaseNotFound, load_case, save_case
from sahay.packet import ApprovalError, approve_packet, build_packet, explain_deterministic
from sahay.rules import run_all_checks
from sahay.schemas import CaseFile
from tests.factories import make_claim, make_policy


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CASES_DIR", tmp_path / "cases")
    monkeypatch.setattr(config, "AUDIT_LOG", tmp_path / "audit.jsonl")


def test_case_round_trip():
    case = CaseFile(case_id="abc-1", policy=make_policy(), claim=make_claim())
    save_case(case)
    assert load_case("abc-1") == case


@pytest.mark.parametrize("bad_id", ["../secret", "a/b", "", "x" * 80, "with space"])
def test_bad_case_ids_are_rejected(bad_id):
    with pytest.raises(CaseNotFound):
        load_case(bad_id)


def test_missing_case_raises():
    with pytest.raises(CaseNotFound):
        load_case("does-not-exist")


def test_packet_is_a_draft_and_mentions_problems():
    case = CaseFile(
        case_id="p1", policy=make_policy(), claim=make_claim(patient_name="Rahul Menon")
    )
    packet = build_packet(case, run_all_checks(case.policy, case.claim))
    assert packet.verdict == "needs_fixes"
    assert packet.approved is False
    assert "DRAFT, NOT SUBMITTED" in packet.markdown
    assert "not listed as an insured member" in packet.markdown


def test_approval_blocked_when_there_are_red_items():
    case = CaseFile(
        case_id="p2", policy=make_policy(), claim=make_claim(patient_name="Rahul Menon")
    )
    packet = build_packet(case, run_all_checks(case.policy, case.claim))
    with pytest.raises(ApprovalError):
        approve_packet(packet)
    assert approve_packet(packet, acknowledge_risks=True).approved is True


def test_clean_packet_can_be_approved():
    case = CaseFile(case_id="p3", policy=make_policy(), claim=make_claim())
    packet = build_packet(case, run_all_checks(case.policy, case.claim))
    assert packet.verdict == "ready"
    approved = approve_packet(packet)
    assert approved.approved and approved.approved_at is not None


def test_no_submit_function_exists_anywhere():
    import sahay.mcp_server as server
    import sahay.packet as packet

    names = dir(server) + dir(packet)
    assert not [n for n in names if "submit" in n.lower() or "send" in n.lower()]


def test_deterministic_summary_lists_fixes():
    case = CaseFile(
        case_id="p4", policy=make_policy(), claim=make_claim(total_amount_claimed=900000)
    )
    text = explain_deterministic(run_all_checks(case.policy, case.claim))
    assert "To confirm" in text and "Nothing is sent" in text
