"""Central settings. Everything configurable comes from environment variables (.env)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Main model and a backup used when the main one is overloaded (HTTP 503) or rate limited.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")

# Where confirmed cases are stored (the MCP server reads them from here) and the audit log.
CASES_DIR = Path(os.getenv("SAHAY_CASES_DIR", PROJECT_ROOT / "data" / "cases"))
AUDIT_LOG = Path(os.getenv("SAHAY_AUDIT_LOG", PROJECT_ROOT / "logs" / "audit.jsonl"))

# Languages for the final explanation. The checks themselves always run in English.
SUPPORTED_LANGUAGES = {"en": "English", "ml": "Malayalam", "hi": "Hindi", "ta": "Tamil"}

# Document types a person can tag an uploaded file with.
DOCUMENT_TYPES = [
    "claim form",
    "hospital bill",
    "discharge summary",
    "doctor prescription",
    "investigation reports",
    "ID proof",
]
