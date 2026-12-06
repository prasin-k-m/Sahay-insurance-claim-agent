"""The Sahay agent: a LangChain agent that prepares a claim by calling MCP tools.

It is deliberately a constrained workflow, not an open-ended agent:
  tools    = only the three read-only/draft tools from the MCP server
  no tool  = nothing can submit a claim
  output   = a plain-language summary; the checks table shown to the person is produced by
             code (rules.py), so the model's words can never contradict the checks.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass, field

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_mcp_adapters.client import MultiServerMCPClient

from sahay import config
from sahay.audit import log_event
from sahay.llm import content_to_text, get_llm, model_names

SYSTEM_PROMPT = """You are Sahay, an assistant that prepares health insurance claims for a
patient's family. You are given a case_id.

Always do these steps, in this order:
1. Call list_missing_documents with the case_id.
2. Call run_checks with the case_id.
3. Call draft_packet with the case_id.

Then write a short summary for a person with no insurance knowledge (under 200 words):
- Start with the overall verdict in one sentence.
- For each RED (fail) item: what is wrong and what to do, with the clause number.
- For each AMBER (needs_review) item: what to confirm with the insurer.
- One line for what passed.
- End by saying nothing is sent to the insurer until the person approves.

Rules you must follow:
- Use only what the tools returned. Never invent facts, clauses, dates or amounts.
- Never say the claim will be approved or rejected. Say what could cause problems.
- You cannot submit or send anything.
- If a tool returns an error, say so plainly and stop.
- Write in English. Keep numbers, names and clause numbers exactly as given.
"""

REQUIRED_TOOLS = {"list_missing_documents", "run_checks", "draft_packet"}


@dataclass
class AgentOutcome:
    summary: str
    tools_called: list[str] = field(default_factory=list)
    model_used: str = ""


def _mcp_client() -> MultiServerMCPClient:
    # The MCP server is started as a child process and talks over stdio.
    return MultiServerMCPClient(
        {
            "sahay": {
                "command": sys.executable,
                "args": ["-m", "sahay.mcp_server"],
                "transport": "stdio",
                "cwd": str(config.PROJECT_ROOT),
                "env": {
                    "SAHAY_CASES_DIR": str(config.CASES_DIR),
                    "SAHAY_AUDIT_LOG": str(config.AUDIT_LOG),
                    "PYTHONPATH": str(config.PROJECT_ROOT),
                },
            }
        }
    )


def _tools_called(messages) -> list[str]:
    names = []
    for message in messages:
        for call in getattr(message, "tool_calls", None) or []:
            names.append(call["name"])
    return names


async def run_agent(
    case_id: str, llm_factory: Callable[[str], BaseChatModel] = get_llm
) -> AgentOutcome:
    """Run the agent on one case. Tries the main model, then the backup model.
    Raises RuntimeError if the agent could not complete the required steps."""
    tools = await _mcp_client().get_tools()
    last_error: Exception | None = None
    for name in model_names():
        try:
            agent = create_agent(llm_factory(name), tools, system_prompt=SYSTEM_PROMPT)
            result = await agent.ainvoke(
                {
                    "messages": [
                        {"role": "user", "content": f"Prepare the claim for case_id {case_id}."}
                    ]
                }
            )
            messages = result["messages"]
            called = _tools_called(messages)
            if not REQUIRED_TOOLS <= set(called):  # guardrail: all steps must really have run
                raise RuntimeError(f"Agent skipped required steps. Tools called: {called}")
            summary = content_to_text(messages[-1].content)
            if not summary:
                raise RuntimeError("Agent returned an empty summary")
            log_event("agent_done", case_id=case_id, model=name, tools=called)
            return AgentOutcome(summary=summary, tools_called=called, model_used=name)
        except Exception as error:
            last_error = error
            log_event("agent_error", case_id=case_id, model=name, error=str(error)[:300])
    raise RuntimeError(f"The agent could not finish: {last_error}") from last_error
