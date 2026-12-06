"""Data models. Pydantic checks every value when an object is created, so bad data
(for example a negative sum insured from a wrong extraction) is rejected immediately."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Status = Literal["pass", "fail", "needs_review"]  # shown as green, red, amber
Verdict = Literal["ready", "needs_fixes", "needs_review"]


class Exclusion(BaseModel):
    name: str  # e.g. "cosmetic surgery"
    clause: str  # e.g. "4.3"


class ClauseRef(BaseModel):
    term: str  # e.g. "notice"
    clause: str  # e.g. "6.1"


class PolicyTerms(BaseModel):
    """What the policy says. Extracted once from the policy document."""

    policy_number: str
    insurer_name: str
    policyholder_name: str
    insured_members: list[str]
    policy_start: date
    policy_end: date
    sum_insured: int = Field(gt=0)  # in rupees
    initial_waiting_days: int = Field(ge=0)
    specified_illness_waiting_months: int = Field(ge=0)
    specified_illnesses: list[str] = Field(default_factory=list)
    room_rent_limit_per_day: int | None = None
    notice_deadline_hours: int = Field(ge=0)  # time allowed to inform the insurer
    required_documents: list[str]
    exclusions: list[Exclusion] = Field(default_factory=list)
    clause_refs: list[ClauseRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def end_after_start(self):
        if self.policy_end < self.policy_start:
            raise ValueError("policy_end must not be before policy_start")
        return self

    def clause_for(self, term: str) -> str | None:
        for ref in self.clause_refs:
            if ref.term == term:
                return ref.clause
        return None


class ClaimFactsDraft(BaseModel):
    """Facts the AI reads from the hospital papers (it does not decide which papers exist)."""

    patient_name: str
    hospital_name: str
    diagnosis: str
    admission_datetime: datetime
    discharge_date: date
    is_emergency: bool
    is_accident: bool
    insurer_notified_datetime: datetime | None = None
    total_amount_claimed: int = Field(gt=0)
    room_rent_per_day: int | None = None

    @field_validator("admission_datetime", "insurer_notified_datetime")
    @classmethod
    def drop_timezone(cls, value):
        """Gemini may return times like 2026-09-06T15:00:00Z. Remove the timezone so every time
        in the project is a plain local time and can be compared safely."""
        return value.replace(tzinfo=None) if value is not None else value

    @model_validator(mode="after")
    def discharge_not_before_admission(self):
        if self.discharge_date < self.admission_datetime.date():
            raise ValueError("discharge_date must not be before admission")
        return self


class ClaimFacts(ClaimFactsDraft):
    """Draft facts plus the list of documents the person actually uploaded and tagged."""

    documents_provided: list[str]


class CheckResult(BaseModel):
    """The outcome of one rule check."""

    check_id: str
    title: str
    status: Status
    message_en: str
    fix_en: str | None = None  # what the person should do (only for fail / needs_review)
    clause_ref: str | None = None
    evidence: dict[str, str] = Field(default_factory=dict)


class CaseFile(BaseModel):
    """A confirmed policy and claim, stored on disk and referred to by case_id."""

    case_id: str
    policy: PolicyTerms
    claim: ClaimFacts


class ClaimPacket(BaseModel):
    """The prepared claim packet. It is a draft until a person approves it. It is never sent."""

    case_id: str
    verdict: Verdict
    markdown: str
    approved: bool = False
    approved_at: datetime | None = None
