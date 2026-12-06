"""Turns document text into structured data with the language model.
The model only READS here. It never decides anything: decisions are made in rules.py."""

from sahay.audit import log_event
from sahay.llm import ask_structured
from sahay.schemas import ClaimFacts, ClaimFactsDraft, PolicyTerms

POLICY_PROMPT = """You extract terms from a health insurance POLICY document.
Use ONLY the text below. Do not guess. Dates must be real calendar dates. Amounts are whole
rupees (no commas). Copy clause numbers exactly as printed.

Fill clause_refs with the clause number where each of these terms is stated, using exactly these
term names: policy_period, member, sum_insured, initial_waiting, specified_illness, room_rent,
notice, documents.
If the policy has no room rent limit, leave room_rent_limit_per_day empty.

POLICY TEXT:
{text}
"""

CLAIM_PROMPT = """You extract facts about one hospital claim from the documents below.
Use ONLY the text. Do not guess. If the time of an event is not stated, use 00:00.
- is_emergency: true only if the documents say emergency admission.
- is_accident: true only if the documents say the cause was an accident or injury.
- insurer_notified_datetime: when the insurer/TPA was informed, if stated; otherwise leave empty.
- room_rent_per_day: the daily room rent in whole rupees, if stated; otherwise leave empty.
- total_amount_claimed: the total amount claimed in whole rupees.

DOCUMENTS:
{text}
"""


class ExtractionError(Exception):
    pass


def extract_policy_terms(text: str, **kwargs) -> PolicyTerms:
    if not text.strip():
        raise ExtractionError("The policy document is empty or could not be read.")
    try:
        terms = ask_structured(PolicyTerms, POLICY_PROMPT.format(text=text), **kwargs)
    except Exception as error:
        raise ExtractionError(f"Could not read the policy: {error}") from error
    log_event("extract_policy", policy_number=terms.policy_number)
    return terms


def extract_claim_facts(documents: dict[str, str], **kwargs) -> ClaimFacts:
    """documents maps the type the person tagged (e.g. 'hospital bill') to its text.
    The list of documents provided comes from those tags, not from the model."""
    if not documents or not any(t.strip() for t in documents.values()):
        raise ExtractionError("No readable claim documents were provided.")
    joined = "\n\n".join(f"=== {label.upper()} ===\n{text}" for label, text in documents.items())
    try:
        draft = ask_structured(ClaimFactsDraft, CLAIM_PROMPT.format(text=joined), **kwargs)
    except Exception as error:
        raise ExtractionError(f"Could not read the claim documents: {error}") from error
    claim = ClaimFacts(**draft.model_dump(), documents_provided=list(documents))
    log_event("extract_claim", patient=claim.patient_name, documents=list(documents))
    return claim
