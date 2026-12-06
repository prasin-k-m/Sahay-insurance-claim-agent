# Architecture

```mermaid
flowchart TD
    UI[Streamlit screen] -->|policy + claim text| EX[extraction.py<br/>Gemini structured output]
    EX -->|validated Pydantic models| CF[(case file on disk<br/>case_id)]
    UI -->|case_id| AG[agent.py<br/>LangChain create_agent]
    AG -->|MCP, stdio| MS[mcp_server.py<br/>FastMCP]
    MS --> RU[rules.py<br/>9 checks, plain Python]
    MS --> CF
    MS --> AU[(audit log)]
    RU --> PK[packet.py draft packet]
    AG -->|plain-language summary| TR[translate.py<br/>number guard]
    UI -->|checks table from code| RU
    TR --> UI
    UI -->|person approves| AP[approve_packet<br/>nothing is sent]
```

## Why this shape

- **Language models only read and explain.** They never decide whether a claim is OK. All
  decisions are in `rules.py`, which has unit tests and an evaluation set.
- **The agent is a constrained workflow:** three tools, fixed order, and the run is rejected if
  a required step was skipped (`agent.py`).
- **Data never passes through the model.** Tools take a `case_id`; the model cannot alter the
  policy or claim.
- **No submit capability exists.** The only side effects are writing a case file and a log line.

## The 9 checks

policy active on the admission date; patient is an insured member (spelling differences become
"please confirm"); initial waiting period (not for accidents); waiting period for listed
illnesses; insurer informed in time (emergency vs planned); claim within sum insured; room rent
within the limit; required documents attached; treatment not excluded.

Status: **fail** (red) blocks the claim, **needs_review** (amber) needs a person, **pass** (green).
