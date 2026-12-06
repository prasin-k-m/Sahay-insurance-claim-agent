"""Audit log: one JSON line per important event, so every tool call can be reviewed later."""

import json
from datetime import datetime, timezone

from sahay import config


def log_event(event: str, **data) -> None:
    """Append an event. Logging must never break the app, so errors are swallowed."""
    try:
        config.AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        record = {"time": datetime.now(timezone.utc).isoformat(), "event": event, **data}
        with config.AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass
