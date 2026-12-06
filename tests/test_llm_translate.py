import pytest
from pydantic import BaseModel

from sahay import llm
from sahay.llm import LLMUnavailableError, ask_structured, ask_text, content_to_text
from sahay.translate import translate


class Reply:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    def __init__(self, behaviour):
        self.behaviour = behaviour

    def invoke(self, prompt):
        return self.behaviour()

    def with_structured_output(self, schema):
        return self


def no_sleep(_):
    pass


def test_content_to_text_handles_blocks():
    assert content_to_text("  hi ") == "hi"
    assert content_to_text([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]) == "ab"


def test_falls_back_to_second_model_when_first_is_busy(monkeypatch):
    monkeypatch.setattr(llm.config, "GEMINI_MODEL", "main")
    monkeypatch.setattr(llm.config, "GEMINI_FALLBACK_MODEL", "backup")
    seen = []

    def factory(name):
        seen.append(name)
        if name == "main":

            def boom():
                raise RuntimeError("503 UNAVAILABLE")

            return FakeLLM(boom)
        return FakeLLM(lambda: Reply("ok from backup"))

    assert ask_text("hello", llm_factory=factory, retries=2, sleep=no_sleep) == "ok from backup"
    assert seen == ["main", "main", "backup"]


def test_all_models_failing_raises_clear_error(monkeypatch):
    def factory(name):
        def boom():
            raise RuntimeError("down")

        return FakeLLM(boom)

    with pytest.raises(LLMUnavailableError):
        ask_text("hello", llm_factory=factory, retries=1, sleep=no_sleep)


def test_structured_output_invalid_triggers_failure():
    class Item(BaseModel):
        n: int

    def factory(name):
        return FakeLLM(lambda: {"n": "not a number"})

    with pytest.raises(LLMUnavailableError):
        ask_structured(Item, "x", llm_factory=factory, retries=1, sleep=no_sleep)


def test_translation_keeps_numbers_or_falls_back():
    source = "You have 3 problems. See clause 6.1. Claim is Rs 120000."
    def good(name):
        return FakeLLM(lambda: Reply("translated 3 6 1 120000"))

    def bad(name):  # changes a number, so it must be rejected
        return FakeLLM(lambda: Reply("translated 4 6 1 120000"))

    ok = translate(source, "ml", llm_factory=good, retries=1, sleep=no_sleep)
    assert ok.translated and ok.text.startswith("translated")
    rejected = translate(source, "ml", llm_factory=bad, retries=1, sleep=no_sleep)
    assert not rejected.translated and rejected.text == source


def test_english_needs_no_model_and_failure_returns_english():
    assert translate("hello", "en").translated

    def factory(name):
        def boom():
            raise RuntimeError("down")

        return FakeLLM(boom)

    result = translate("hello 1", "ml", llm_factory=factory, retries=1, sleep=no_sleep)
    assert result.text == "hello 1" and not result.translated
