import json
import os
from datetime import datetime, timezone

LOG_FILE = "audit_log.json"


def _load_log():
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []


def _save_log(entries):
    with open(LOG_FILE, "w") as f:
        json.dump(entries, f, indent=2)


def write_entry(entry: dict):
    """Append a new entry to the audit log."""
    entries = _load_log()
    entries.append(entry)
    _save_log(entries)


def get_log(limit: int = 50):
    """Return the most recent log entries."""
    entries = _load_log()
    return entries[-limit:]


def update_entry(content_id: str, updates: dict):
    """Update an existing log entry by content_id. Returns True if found."""
    entries = _load_log()
    for entry in entries:
        if entry.get("content_id") == content_id:
            entry.update(updates)
            _save_log(entries)
            return True
    return False


def get_entry(content_id: str):
    """Retrieve a single log entry by content_id."""
    entries = _load_log()
    for entry in entries:
        if entry.get("content_id") == content_id:
            return entry
    return None


def make_timestamp():
    return datetime.now(timezone.utc).isoformat()
