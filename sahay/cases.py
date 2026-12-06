"""Confirmed cases are saved as JSON files. The agent only ever passes a case_id around,
so the language model can never alter the policy or claim data."""

import re

from sahay import config
from sahay.schemas import CaseFile

_CASE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class CaseNotFound(Exception):
    pass


def _path(case_id: str):
    if not _CASE_ID.match(case_id):  # blocks things like "../../secret"
        raise CaseNotFound(f"Invalid case id: {case_id!r}")
    return config.CASES_DIR / f"{case_id}.json"


def save_case(case: CaseFile) -> None:
    path = _path(case.case_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(case.model_dump_json(indent=2), encoding="utf-8")


def load_case(case_id: str) -> CaseFile:
    path = _path(case_id)
    if not path.exists():
        raise CaseNotFound(f"No case with id {case_id!r}")
    return CaseFile.model_validate_json(path.read_text(encoding="utf-8"))
