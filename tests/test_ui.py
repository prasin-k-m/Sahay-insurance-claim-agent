"""Runs the Streamlit app headlessly in demo mode (no key, no network)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SAHAY_CASES_DIR", str(tmp_path / "cases"))
    monkeypatch.setenv("SAHAY_AUDIT_LOG", str(tmp_path / "audit.jsonl"))


def _by_label(elements, label):
    return next(e for e in elements if e.label == label)


def _load_case(index: int) -> AppTest:
    from eval.run_eval import load_cases

    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    # set_value takes the real option value (the case id), not the label shown on screen
    _by_label(at.selectbox, "Choose a sample case").set_value(load_cases()[index]["case_id"])
    _by_label(at.button, "Load this case").click()
    return at.run()


def test_demo_flow_loads_a_case_and_shows_checks():
    at = _load_case(3)
    assert not at.exception
    assert any("Checks" in s.value for s in at.subheader)


def test_risky_case_cannot_be_approved_without_accepting_risk():
    # pick a case that must get a red result: a patient who is not an insured member
    from eval.run_eval import load_cases

    cases = load_cases()
    index = next(i for i, c in enumerate(cases) if c["defects"] == ["not_insured_member"])
    at = _load_case(index)
    _by_label(at.button, "Approve packet").click()
    at.run()
    assert at.error  # blocked with an explanation
    assert "approved" not in at.session_state
