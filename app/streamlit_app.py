"""Sahay: Streamlit screen. Run with:  streamlit run app/streamlit_app.py

Flow:  1 policy -> 2 claim documents -> 3 confirm what was read -> 4 Sahay prepares ->
       5 person approves (nothing is ever sent).
Demo mode uses the built-in synthetic cases and needs no API key."""

import asyncio
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sahay import config  # noqa: E402
from sahay.agent import run_agent  # noqa: E402
from sahay.cases import save_case  # noqa: E402
from sahay.documents import read_document  # noqa: E402
from sahay.extraction import ExtractionError, extract_claim_facts, extract_policy_terms  # noqa: E402
from sahay.packet import ApprovalError, approve_packet, build_packet, explain_deterministic  # noqa: E402
from sahay.rules import run_all_checks  # noqa: E402
from sahay.schemas import CaseFile, ClaimFacts, PolicyTerms  # noqa: E402
from sahay.translate import translate  # noqa: E402

BADGE = {"pass": "🟢 Passed", "fail": "🔴 Fix this", "needs_review": "🟠 Please confirm"}

st.set_page_config(page_title="Sahay", page_icon="🤝", layout="centered")


@st.cache_data
def demo_cases() -> list[dict]:
    lines = (ROOT / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


def show_policy(policy: PolicyTerms) -> None:
    """The policy terms in plain words, instead of raw JSON."""
    limit = policy.room_rent_limit_per_day
    rows = {
        "Policy number": policy.policy_number,
        "Insurer": policy.insurer_name,
        "Policyholder": policy.policyholder_name,
        "Insured members": ", ".join(policy.insured_members),
        "Policy period": f"{policy.policy_start:%d %b %Y} to {policy.policy_end:%d %b %Y}",
        "Sum insured": f"Rs {policy.sum_insured:,}",
        "Initial waiting period": f"{policy.initial_waiting_days} days",
        "Longer waiting period": f"{policy.specified_illness_waiting_months} months for: "
        + (", ".join(policy.specified_illnesses) or "none listed"),
        "Room rent limit": f"Rs {limit:,} per day" if limit else "No limit",
        "Insurer must be informed within": f"{policy.notice_deadline_hours} hours",
        "Documents required": ", ".join(policy.required_documents),
        "Not covered": "; ".join(f"{e.name} (clause {e.clause})" for e in policy.exclusions)
        or "nothing listed",
    }
    for label, value in rows.items():
        st.markdown(f"- **{label}:** {value}")


def edit_claim(claim: ClaimFacts) -> ClaimFacts | None:
    """Shows what the AI read as a form the person can correct. Returns the confirmed claim."""
    with st.form("confirm_claim"):
        patient = st.text_input("Patient name", claim.patient_name)
        hospital = st.text_input("Hospital", claim.hospital_name)
        diagnosis = st.text_input("Diagnosis", claim.diagnosis)
        c1, c2 = st.columns(2)
        adm_date = c1.date_input("Admission date", claim.admission_datetime.date())
        adm_time = c2.time_input("Admission time", claim.admission_datetime.time())
        discharge = st.date_input("Discharge date", claim.discharge_date)
        c3, c4 = st.columns(2)
        emergency = c3.checkbox("Emergency admission", claim.is_emergency)
        accident = c4.checkbox("Caused by an accident", claim.is_accident)
        informed = claim.insurer_notified_datetime
        was_informed = st.checkbox("The insurer was informed before or during the stay",
                                   informed is not None)
        c5, c6 = st.columns(2)
        inf_date = c5.date_input("Date insurer was informed",
                                 (informed or claim.admission_datetime).date())
        inf_time = c6.time_input("Time insurer was informed",
                                 (informed or claim.admission_datetime).time())
        amount = st.number_input("Total amount claimed (Rs)", min_value=1,
                                 value=int(claim.total_amount_claimed), step=500)
        rent = st.number_input("Room rent per day (Rs, 0 if none)", min_value=0,
                               value=int(claim.room_rent_per_day or 0), step=100)
        st.write("**Documents you attached:** " + ", ".join(claim.documents_provided))
        confirmed = st.form_submit_button("Yes, this is correct. Continue", type="primary")
    if not confirmed:
        return None
    try:
        return ClaimFacts(
            patient_name=patient, hospital_name=hospital, diagnosis=diagnosis,
            admission_datetime=datetime.combine(adm_date, adm_time),
            discharge_date=discharge, is_emergency=emergency, is_accident=accident,
            insurer_notified_datetime=datetime.combine(inf_date, inf_time) if was_informed else None,  # noqa: E501
            total_amount_claimed=int(amount), room_rent_per_day=int(rent) or None,
            documents_provided=claim.documents_provided,
        )
    except ValidationError as error:
        st.error("Please fix this: " + "; ".join(e["msg"] for e in error.errors()))
        return None


def reset():
    for key in list(st.session_state.keys()):
        if key != "lang":
            del st.session_state[key]


def show_checks(results):
    for r in results:
        with st.container(border=True):
            st.markdown(f"**{r.title}**  \n{BADGE[r.status]}")
            st.write(r.message_en + (f" (clause {r.clause_ref})" if r.clause_ref else ""))
            if r.fix_en and r.status != "pass":
                st.caption(f"What to do: {r.fix_en}")


# ---------------- sidebar ----------------
with st.sidebar:
    st.title("🤝 Sahay")
    st.caption("Prepares a health insurance claim. Sample data only. Nothing is ever sent.")
    st.session_state.setdefault("lang", "en")
    st.session_state.lang = st.selectbox(
        "Language for the explanation",
        list(config.SUPPORTED_LANGUAGES),
        format_func=config.SUPPORTED_LANGUAGES.get,
        index=list(config.SUPPORTED_LANGUAGES).index(st.session_state.lang),
    )
    mode = st.radio("Mode", ["Demo (no AI key needed)", "Upload my own sample documents"])
    if st.button("Start over"):
        reset()
        st.rerun()

st.header("Sahay: claim preparation assistant")
st.info("Use only invented sample data. Do not upload real personal or medical documents.")

# ---------------- step 1-2: get policy and claim ----------------
if "case" not in st.session_state:
    if mode.startswith("Demo"):
        cases = demo_cases()
        labels = {
            c["case_id"]: f"{c['case_id']}: "
            + (", ".join(c["defects"]) or "clean case")
            + (f" ({c['note']})" if c["note"] else "")
            for c in cases
        }
        pick = st.selectbox("Choose a sample case", list(labels), format_func=labels.get)
        if st.button("Load this case", type="primary"):
            chosen = next(c for c in cases if c["case_id"] == pick)
            case = CaseFile(
                case_id=f"demo-{uuid.uuid4().hex[:8]}",
                policy=PolicyTerms.model_validate(chosen["policy"]),
                claim=ClaimFacts.model_validate(chosen["claim"]),
            )
            save_case(case)
            st.session_state.case = case
            st.rerun()
    else:
        st.subheader("1. Policy document")
        policy_file = st.file_uploader("Policy (PDF or text)", type=["pdf", "txt"])
        st.subheader("2. Claim documents")
        claim_files = st.file_uploader(
            "Hospital papers", type=["pdf", "txt"], accept_multiple_files=True
        )
        tags = {}
        for f in claim_files or []:
            tags[f.name] = st.selectbox(
                f"What is {f.name}?", config.DOCUMENT_TYPES, key=f"tag-{f.name}"
            )
        if st.button(
            "Read my documents", type="primary", disabled=not (policy_file and claim_files)
        ):
            with st.spinner("Reading the documents..."):
                try:
                    policy = extract_policy_terms(
                        read_document(policy_file.name, policy_file.getvalue())
                    )
                    docs = {}
                    for f in claim_files:
                        docs.setdefault(tags[f.name], "")
                        docs[tags[f.name]] += read_document(f.name, f.getvalue()) + "\n"
                    claim = extract_claim_facts(docs)
                    st.session_state.draft = (policy, claim)
                    st.rerun()
                except ExtractionError as error:
                    st.error(f"{error} Please check the files and try again.")

        if "draft" in st.session_state:
            policy, claim = st.session_state.draft
            st.subheader("3. Please confirm what Sahay read")
            st.caption("The AI can make mistakes. Compare with your papers and correct anything "
                       "that is wrong before you continue.")
            with st.expander("The policy (what Sahay read)", expanded=True):
                show_policy(policy)
                st.caption("If something here is wrong, do not continue. Try again or use a "
                           "clearer copy of the policy.")
            st.markdown("**The claim (you can correct these)**")
            confirmed_claim = edit_claim(claim)
            if confirmed_claim is not None:
                case = CaseFile(case_id=f"case-{uuid.uuid4().hex[:8]}", policy=policy,
                                claim=confirmed_claim)
                save_case(case)
                st.session_state.case = case
                del st.session_state["draft"]
                st.rerun()
    st.stop()

# ---------------- step 4: Sahay prepares ----------------
case: CaseFile = st.session_state.case
st.success(f"Case loaded: {case.claim.patient_name}, {case.claim.diagnosis}")
results = run_all_checks(case.policy, case.claim)  # always computed by code
packet = build_packet(case, results)

if "summary" not in st.session_state:
    if mode.startswith("Demo"):
        st.session_state.summary = explain_deterministic(results)
        st.session_state.agent_note = "Demo mode: summary written by code, no AI call."
    else:
        with st.spinner("Sahay is checking your claim..."):
            try:
                outcome = asyncio.run(run_agent(case.case_id))
                st.session_state.summary = outcome.summary
                st.session_state.agent_note = f"Agent ({outcome.model_used}) called: " + ", ".join(
                    outcome.tools_called
                )
            except Exception as error:  # graceful failure: fall back to the code-written summary
                st.session_state.summary = explain_deterministic(results)
                st.session_state.agent_note = (
                    f"The AI assistant was not available ({str(error)[:80]}). "
                    "This summary was written by code. The checks below are unaffected."
                )

st.subheader("Summary")
translation = translate(st.session_state.summary, st.session_state.lang)
st.write(translation.text)
if st.session_state.lang != "en" and not translation.translated:
    st.warning("Translation was not available or could not be trusted, so English is shown.")
st.caption(st.session_state.agent_note)

st.subheader("Checks (computed by code, not by the AI)")
show_checks(results)

# ---------------- step 5: approval ----------------
st.subheader("Claim packet (draft)")
with st.expander("Preview the packet"):
    st.markdown(packet.markdown)
st.download_button(
    "Download packet (Markdown)", packet.markdown, file_name=f"claim_packet_{case.case_id}.md"
)

st.subheader("Your approval")
st.write(
    "Sahay never sends anything. If you approve, the packet is marked ready for YOU to "
    "submit to the insurer yourself."
)
risk = False
if packet.verdict == "needs_fixes":
    risk = st.checkbox(
        "I understand there are problems that could block this claim and I still want to approve."
    )
if st.button("Approve packet", type="primary"):
    try:
        st.session_state.approved = approve_packet(packet, acknowledge_risks=risk)
    except ApprovalError as error:
        st.error(str(error))
if "approved" in st.session_state:
    st.success(
        "Approved by you. Submit the packet to your insurer yourself. Sahay has not "
        "sent it anywhere."
    )
