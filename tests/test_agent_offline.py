"""Tests the agent loop and the MCP tools end to end, with a scripted model instead of Gemini."""

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage

from sahay import agent, config
from sahay.cases import save_case
from sahay.schemas import CaseFile
from tests.factories import make_claim, make_policy
from tests.fakes import ScriptedChatModel, tool_call


@pytest.fixture(autouse=True)
def isolated_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CASES_DIR", tmp_path / "cases")
    monkeypatch.setattr(config, "AUDIT_LOG", tmp_path / "audit.jsonl")


def _factory(script):
    return lambda name: ScriptedChatModel(script=script)


def test_agent_calls_all_three_tools_and_returns_summary():
    save_case(
        CaseFile(case_id="c1", policy=make_policy(), claim=make_claim(patient_name="Rahul Menon"))
    )
    script = [
        AIMessage(
            content="",
            tool_calls=[
                tool_call("list_missing_documents", "c1", "1"),
                tool_call("run_checks", "c1", "2"),
                tool_call("draft_packet", "c1", "3"),
            ],
        ),
        AIMessage(content="The claim has a problem. Nothing is sent until you approve."),
    ]
    outcome = asyncio.run(agent.run_agent("c1", llm_factory=_factory(script)))
    assert set(outcome.tools_called) == agent.REQUIRED_TOOLS
    assert "Nothing is sent" in outcome.summary
    log_lines = (config.AUDIT_LOG).read_text().splitlines()
    events = [json.loads(line)["event"] for line in log_lines]
    assert "tool_run_checks" in events and "agent_done" in events


def test_agent_that_skips_steps_is_rejected():
    save_case(CaseFile(case_id="c2", policy=make_policy(), claim=make_claim()))
    script = [AIMessage(content="All fine, nothing to do.")]  # never calls a tool
    with pytest.raises(RuntimeError):
        asyncio.run(agent.run_agent("c2", llm_factory=_factory(script)))


def test_unknown_case_returns_error_from_tool_not_a_crash():
    script = [
        AIMessage(
            content="",
            tool_calls=[
                tool_call("list_missing_documents", "nope", "1"),
                tool_call("run_checks", "nope", "2"),
                tool_call("draft_packet", "nope", "3"),
            ],
        ),
        AIMessage(content="The case could not be found."),
    ]
    outcome = asyncio.run(agent.run_agent("nope", llm_factory=_factory(script)))
    assert "could not be found" in outcome.summary
