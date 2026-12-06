from datetime import date, datetime

import pytest
from pydantic import ValidationError

from tests.factories import make_claim, make_policy


def test_valid_policy_is_accepted():
    assert make_policy().sum_insured == 500000


def test_policy_ending_before_start_is_rejected():
    with pytest.raises(ValidationError):
        make_policy(policy_end=date(2025, 12, 31))


def test_negative_sum_insured_is_rejected():
    with pytest.raises(ValidationError):
        make_policy(sum_insured=-5)


def test_discharge_before_admission_is_rejected():
    with pytest.raises(ValidationError):
        make_claim(admission_datetime=datetime(2026, 6, 10, 9, 0), discharge_date=date(2026, 6, 9))


def test_clause_lookup():
    assert make_policy().clause_for("notice") == "6.1"
    assert make_policy().clause_for("unknown") is None
