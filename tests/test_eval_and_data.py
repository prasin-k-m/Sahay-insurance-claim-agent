from pathlib import Path

from eval.run_eval import evaluate, load_cases
from sahay.documents import read_document

ROOT = Path(__file__).resolve().parent.parent


def test_evaluation_has_no_false_all_clear_and_no_mismatch():
    metrics = evaluate()
    assert metrics["cases"] >= 50
    assert metrics["mismatches"] == []
    assert metrics["false_all_clear"] == 0
    assert metrics["false_alarm"] == 0


def test_every_defect_type_is_covered_by_cases():
    planted = {d for case in load_cases() for d in case["defects"]}
    assert len(planted) >= 11


def test_policy_pdf_can_be_read_back():
    pdf = (ROOT / "data" / "synthetic" / "policies" / "policy_a.pdf").read_bytes()
    text = read_document("policy_a.pdf", pdf)
    assert "Sum insured" in text and "SYN-A-1001" in text
