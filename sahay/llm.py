"""One place that talks to Gemini. Free-tier models sometimes answer 503 (busy) or 429
(rate limited), so every call retries and then falls back to a second model.
Graceful failure: if everything fails we raise LLMUnavailableError and callers use a
code-written fallback instead of crashing."""

import time
from collections.abc import Callable

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel

from sahay import config
from sahay.audit import log_event


class LLMUnavailableError(Exception):
    pass


def get_llm(model_name: str) -> BaseChatModel:
    # Imported here so the rest of the project (and its tests) work without a key.
    # Note: no temperature is set on purpose; Gemini 3 models work best with the default.
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=model_name)


def model_names() -> list[str]:
    names = [config.GEMINI_MODEL, config.GEMINI_FALLBACK_MODEL]
    return [n for i, n in enumerate(names) if n and n not in names[:i]]


def content_to_text(content) -> str:
    """Gemini may return a string or a list of content blocks. Always give back a string."""
    if isinstance(content, str):
        return content.strip()
    parts = []
    for block in content or []:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type", "text") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts).strip()


def with_fallback(
    call: Callable[[BaseChatModel], object],
    llm_factory: Callable[[str], BaseChatModel] = get_llm,
    retries: int = 2,
    sleep: Callable[[float], None] = time.sleep,
):
    last_error = None
    for name in model_names():
        for attempt in range(1, retries + 1):
            try:
                return call(llm_factory(name))
            except Exception as error:  # network, 503, 429, bad output ...
                last_error = error
                # log_event("llm_error", model=name, attempt=attempt, error=str(error)[:200])
                # sleep(2 * attempt)
                log_event("llm_error", model=name, attempt=attempt, error=str(error)[:200])
                if "RESOURCE_EXHAUSTED" in str(error) or "429" in str(error):
                    break  # quota used up: try the next model instead of retrying this one
                sleep(2 * attempt)
    raise LLMUnavailableError(f"All models failed. Last error: {last_error}") from last_error


def ask_text(prompt: str, **kwargs) -> str:
    return with_fallback(lambda llm: content_to_text(llm.invoke(prompt).content), **kwargs)


def ask_structured(schema: type[BaseModel], prompt: str, **kwargs):
    """Ask for output in the exact shape of a Pydantic model. Invalid output raises and retries."""

    def call(llm):
        result = llm.with_structured_output(schema).invoke(prompt)
        if result is None:
            raise ValueError("Model returned no structured output")
        return result if isinstance(result, schema) else schema.model_validate(result)

    return with_fallback(call, **kwargs)
