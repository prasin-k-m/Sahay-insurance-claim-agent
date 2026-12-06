"""Helpers that build valid synthetic policies and claims for tests."""

from datetime import date, datetime

from sahay.schemas import ClaimFacts, ClauseRef, Exclusion, PolicyTerms

DOCS = ["claim form", "hospital bill", "discharge summary", "doctor prescription", "ID proof"]


def make_policy(**overrides) -> PolicyTerms:
    data = dict(
        policy_number="SYN-001",
        insurer_name="Demo Insurer Ltd",
        policyholder_name="Asha Nair",
        insured_members=["Asha Nair", "Gopalan Nair"],
        policy_start=date(2026, 1, 1),
        policy_end=date(2026, 12, 31),
        sum_insured=500000,
        initial_waiting_days=30,
        specified_illness_waiting_months=24,
        specified_illnesses=["cataract", "hernia"],
        room_rent_limit_per_day=5000,
        notice_deadline_hours=48,
        required_documents=DOCS,
        exclusions=[Exclusion(name="cosmetic surgery", clause="4.3")],
        clause_refs=[
            ClauseRef(term="policy_period", clause="2.1"),
            ClauseRef(term="member", clause="2.3"),
            ClauseRef(term="initial_waiting", clause="4.1"),
            ClauseRef(term="specified_illness", clause="4.2"),
            ClauseRef(term="notice", clause="6.1"),
            ClauseRef(term="documents", clause="6.3"),
            ClauseRef(term="sum_insured", clause="3.1"),
            ClauseRef(term="room_rent", clause="3.4"),
        ],
    )
    data.update(overrides)
    return PolicyTerms(**data)


def make_claim(**overrides) -> ClaimFacts:
    data = dict(
        patient_name="Gopalan Nair",
        hospital_name="Demo Care Hospital",
        diagnosis="Viral pneumonia",
        admission_datetime=datetime(2026, 6, 10, 9, 0),
        discharge_date=date(2026, 6, 14),
        is_emergency=True,
        is_accident=False,
        insurer_notified_datetime=datetime(2026, 6, 10, 15, 0),
        total_amount_claimed=120000,
        room_rent_per_day=4000,
        documents_provided=list(DOCS),
    )
    data.update(overrides)
    return ClaimFacts(**data)
