"""
Append-only audit log. Every field the agent drafts gets an entry the moment
it's drafted (proposed), and a second entry when/if it's actually written
(executed) -- so there's always a record of what the agent suggested even if
a human rejected or edited it before approving. This is the record you'd
want if anyone ever asks "did the AI write this, and did a human check it."
"""
from __future__ import annotations
import json
import time
from pathlib import Path

LOG_DIR = Path(__file__).parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)


def _log_path() -> Path:
    return LOG_DIR / f"audit_{time.strftime('%Y-%m-%d')}.jsonl"


def log_event(event_type: str, **fields) -> None:
    """event_type: proposed | edited | approved | rejected | executed | error"""
    entry = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "event_type": event_type,
        **fields,
    }
    with open(_log_path(), "a") as f:
        f.write(json.dumps(entry) + "\n")


def read_today() -> list[dict]:
    p = _log_path()
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
