# Sahay: an AI agent that prepares a health insurance claim

Built for **Homingo Hackathon Edition 01, Agents track** (statement A3, a personal staff for everyone).

Insurers already use AI agents to check and settle claims. Families filing a claim mostly have
no such help: long policy documents, missing papers, and rejection letters that are hard to
understand. Sahay works on the **policyholder's side**. It reads the policy, checks the claim
documents against the policy terms, explains what is wrong in plain words (English, Malayalam,
Hindi, Tamil), and prepares the claim packet. **A person approves. Sahay never sends anything.**

> All data in this project is synthetic. Do not upload real personal or medical documents.

**Demo video:** https://youtu.be/tCpBPzclexw?si=G_eYnXEyUyUaQts0

## How it works

```
Streamlit screen
   -> reads policy + claim documents (Gemini, structured output)
   -> person confirms what was read
   -> LangChain agent calls MCP tools by case_id
        list_missing_documents | run_checks | draft_packet
   -> rule checks in plain Python (no AI), 9 checks, each with the policy clause
   -> summary in the person's language  -> person approves (nothing is sent)
```

Design choices that make it reliable (see `docs/architecture.md`):

1. **Rules are code, not AI.** `sahay/rules.py` is plain Python with unit tests.
2. **The agent cannot change data.** Tools take only a `case_id`; data is read from disk.
3. **There is no "submit" tool.** A test checks that no send/submit function exists.
4. **The checks table is produced by code**, so the AI's words can never contradict it.
5. **Human approval is required**, and a packet with red items needs an explicit risk acceptance.
6. **Graceful failure:** retry, then a backup model, then a code-written summary.
7. **Audit log** of every tool call in `logs/audit.jsonl`.
8. **Translation guard:** if numbers change in translation, English is shown instead.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m pytest -q               # 54 tests
streamlit run app/streamlit_app.py
```

**Demo mode needs no API key.** Pick a sample case in the app. To use your own sample documents
and the AI agent, copy `.env.example` to `.env` and add a free Gemini key from Google AI Studio.

```bash
python scripts/generate_synthetic.py   # regenerate the synthetic policies, documents, cases
python -m eval.run_eval                # rule-check evaluation -> eval/results.md
python -m eval.run_eval --live 10      # test the AI reading on 10 cases (needs a key)
```

## Evaluation

**1. Rule checks (no AI): 58 synthetic cases.** The cases have deliberately planted mistakes
(11 defect types, 2 policies). Results are in `eval/results.md`. Read `docs/limitations.md`
before quoting any number: the expected answers come from the same generator that plants the
defects, so this is a regression and consistency test, not proof of accuracy on real policies.

**2. AI document reading (live, Gemini): 5 cases.** Every field was read correctly (details in
`eval/results_live.md`). The 5 cases were the first five in the set, all clean cases from
policy A, so this is a small sample from one policy layout. It does not show accuracy on other
policies or on cases with planted defects.

## Tools, models and libraries

Gemini API (free tier) through `langchain-google-genai`; LangChain `create_agent`; LangGraph
(installed with LangChain); `fastmcp` and `langchain-mcp-adapters` for MCP; Pydantic; Streamlit;
pypdf and reportlab (synthetic PDFs); pytest and ruff. AI coding assistance was used while
building; the author reviewed and can explain every file.

## Project layout

```
sahay/        schemas, rules, mcp_server, agent, extraction, llm, translate, packet, audit
app/          Streamlit screen
scripts/      synthetic data generator
eval/         labelled cases and evaluation runner
tests/        54 tests (rules, MCP + agent loop with a scripted model, packet, UI, eval)
docs/         architecture, limitations, demo script
```
