from datetime import date, datetime

from sahay import rules
from sahay.rules import add_months, normalize, overall_verdict, run_all_checks
from tests.factories import make_claim, make_policy


def status_of(check, **claim_overrides):
    return check(make_policy(), make_claim(**claim_overrides)).status


def test_clean_claim_is_ready():
    results = run_all_checks(make_policy(), make_claim())
    assert all(r.status == "pass" for r in results)
    assert overall_verdict(results) == "ready"


def test_normalize_and_add_months():
    assert normalize("  Asha   NAIR. ") == "asha nair"
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 1, 1), 24) == date(2028, 1, 1)


# policy period
def test_policy_active_boundaries():
    assert (
        status_of(
            rules.check_policy_active,
            admission_datetime=datetime(2026, 1, 1, 8, 0),
            discharge_date=date(2026, 1, 3),
        )
        == "pass"
    )
    assert (
        status_of(
            rules.check_policy_active,
            admission_datetime=datetime(2026, 12, 31, 8, 0),
            discharge_date=date(2026, 12, 31),
        )
        == "pass"
    )
    assert (
        status_of(
            rules.check_policy_active,
            admission_datetime=datetime(2027, 1, 2, 8, 0),
            discharge_date=date(2027, 1, 4),
        )
        == "fail"
    )


# member and name
def test_member_exact_with_different_case_passes():
    assert status_of(rules.check_member_covered, patient_name="gopalan  NAIR") == "pass"


def test_member_small_spelling_difference_needs_review():
    assert status_of(rules.check_member_covered, patient_name="Gopalan Nairr") == "needs_review"


def test_member_different_person_fails():
    assert status_of(rules.check_member_covered, patient_name="Rahul Menon") == "fail"


# waiting periods
def test_initial_waiting_fail_and_boundary():
    early = dict(
        admission_datetime=datetime(2026, 1, 20, 9, 0),
        discharge_date=date(2026, 1, 22),
        insurer_notified_datetime=datetime(2026, 1, 20, 10, 0),
    )
    assert status_of(rules.check_initial_waiting, **early) == "fail"
    on_day_30 = dict(
        early, admission_datetime=datetime(2026, 1, 31, 9, 0), discharge_date=date(2026, 2, 2)
    )
    assert status_of(rules.check_initial_waiting, **on_day_30) == "pass"


def test_initial_waiting_does_not_apply_to_accident():
    early = dict(
        admission_datetime=datetime(2026, 1, 10, 9, 0),
        discharge_date=date(2026, 1, 12),
        is_accident=True,
    )
    assert status_of(rules.check_initial_waiting, **early) == "pass"


def test_specified_illness_inside_and_after_waiting():
    inside = dict(
        diagnosis="Bilateral cataract surgery",
        admission_datetime=datetime(2026, 6, 10, 9, 0),
        is_emergency=False,
        insurer_notified_datetime=datetime(2026, 6, 1, 9, 0),
    )
    assert status_of(rules.check_specified_illness, **inside) == "fail"
    # policy that started long ago: waiting is over
    old = make_policy(policy_start=date(2023, 1, 1), policy_end=date(2026, 12, 31))
    assert rules.check_specified_illness(old, make_claim(**inside)).status == "pass"


def test_unlisted_diagnosis_passes_specified_illness():
    assert status_of(rules.check_specified_illness, diagnosis="Dengue fever") == "pass"


# notice
def test_notice_emergency_within_and_after_deadline():
    ok = dict(insurer_notified_datetime=datetime(2026, 6, 12, 9, 0))  # exactly 48h
    late = dict(insurer_notified_datetime=datetime(2026, 6, 12, 9, 1))
    assert status_of(rules.check_notice, **ok) == "pass"
    assert status_of(rules.check_notice, **late) == "fail"


def test_notice_planned_needs_advance_notice():
    planned_ok = dict(is_emergency=False, insurer_notified_datetime=datetime(2026, 6, 5, 9, 0))
    planned_late = dict(is_emergency=False, insurer_notified_datetime=datetime(2026, 6, 10, 1, 0))
    assert status_of(rules.check_notice, **planned_ok) == "pass"
    assert status_of(rules.check_notice, **planned_late) == "fail"


def test_notice_missing_date_needs_review():
    assert status_of(rules.check_notice, insurer_notified_datetime=None) == "needs_review"


# amount, room rent
def test_amount_over_sum_insured_needs_review():
    assert status_of(rules.check_amount, total_amount_claimed=500000) == "pass"
    assert status_of(rules.check_amount, total_amount_claimed=500001) == "needs_review"


def test_room_rent_limit():
    assert status_of(rules.check_room_rent, room_rent_per_day=5000) == "pass"
    assert status_of(rules.check_room_rent, room_rent_per_day=5001) == "needs_review"
    assert status_of(rules.check_room_rent, room_rent_per_day=None) == "pass"
    no_limit = make_policy(room_rent_limit_per_day=None)
    assert rules.check_room_rent(no_limit, make_claim(room_rent_per_day=9000)).status == "pass"


# documents
def test_missing_document_fails_and_names_it():
    docs = [d for d in make_claim().documents_provided if d != "discharge summary"]
    result = rules.check_documents(make_policy(), make_claim(documents_provided=docs))
    assert result.status == "fail"
    assert "discharge summary" in result.message_en


def test_document_label_with_extra_words_still_counts():
    docs = [
        "Claim form (signed)",
        "hospital bill - original",
        "discharge summary",
        "doctor prescription",
        "ID proof",
    ]
    assert status_of(rules.check_documents, documents_provided=docs) == "pass"


# exclusions
def test_excluded_treatment_needs_review_with_clause():
    result = rules.check_exclusions(make_policy(), make_claim(diagnosis="Cosmetic surgery of nose"))
    assert result.status == "needs_review"
    assert result.clause_ref == "4.3"


# verdict
def test_verdict_priority_fail_over_review():
    claim = make_claim(patient_name="Rahul Menon", total_amount_claimed=900000)
    results = run_all_checks(make_policy(), claim)
    assert overall_verdict(results) == "needs_fixes"


def test_verdict_review_only():
    results = run_all_checks(make_policy(), make_claim(total_amount_claimed=900000))
    assert overall_verdict(results) == "needs_review"
