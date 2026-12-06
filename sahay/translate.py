"""Translates the final explanation. The checks always run in English; only the words shown
to the person are translated. A guard makes sure numbers survive the translation."""

import re
from dataclasses import dataclass

from sahay import config
from sahay.audit import log_event
from sahay.llm import LLMUnavailableError, ask_text

PROMPT = """Translate the text below into {language}.
Rules:
- Use simple everyday words that a person with little schooling would understand.
- Keep every number, amount, date, clause number and person name exactly as written (use the
  digits 0-9, not local numerals).
- Do not add, remove or soften anything. Do not add advice.
- Return only the translation.

TEXT:
{text}
"""


@dataclass
class Translation:
    text: str
    translated: bool  # False means the original English text is returned


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text))


def translate(text: str, lang: str, **kwargs) -> Translation:
    if lang == "en" or lang not in config.SUPPORTED_LANGUAGES:
        return Translation(text, translated=(lang == "en"))
    prompt = PROMPT.format(language=config.SUPPORTED_LANGUAGES[lang], text=text)
    try:
        out = ask_text(prompt, **kwargs)
    except LLMUnavailableError:
        return Translation(text, translated=False)
    if not out or not _numbers(text) <= _numbers(out):
        log_event("translation_rejected", lang=lang, reason="numbers changed or empty")
        return Translation(text, translated=False)
    return Translation(out, translated=True)
