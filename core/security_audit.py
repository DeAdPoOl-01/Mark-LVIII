"""Minimal privacy-preserving audit trail for security-sensitive actions.

Only event metadata is stored. Confirmation titles, paths, message bodies,
credentials and other user-provided details are intentionally excluded.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

_LOG_PATH = Path(__file__).resolve().parents[1] / "logs" / "security_audit.jsonl"
_MAX_BYTES = 2 * 1024 * 1024
_BACKUPS = 3
_LOCK = threading.Lock()
_CATEGORY_RE = re.compile(r"[^a-z0-9_.-]+")


def _category(value: Optional[str]) -> str:
    raw = str(value or "unknown").split(":", 1)[0].casefold()
    safe = _CATEGORY_RE.sub("_", raw)[:48]
    return safe or "unknown"


def _rotate_if_needed(path: Path) -> None:
    try:
        if not path.exists() or path.stat().st_size < _MAX_BYTES:
            return
        oldest = path.with_name(path.name + f".{_BACKUPS}")
        oldest.unlink(missing_ok=True)
        for index in range(_BACKUPS - 1, 0, -1):
            src = path.with_name(path.name + f".{index}")
            if src.exists():
                src.replace(path.with_name(path.name + f".{index + 1}"))
        path.replace(path.with_name(path.name + ".1"))
    except Exception:
        # Audit failure must never crash a user action, but callers can inspect
        # the returned boolean from record().
        pass


def record(event: str, *, request_id: Optional[str] = None,
           category: Optional[str] = None) -> bool:
    """Append one metadata-only event. Never pass message/file contents here."""
    entry = {
        "timestamp": time.time(),
        "event": _category(event),
        "request_id": request_id or uuid.uuid4().hex,
        "category": _category(category),
    }
    try:
        with _LOCK:
            _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            _rotate_if_needed(_LOG_PATH)
            with _LOG_PATH.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(entry, ensure_ascii=True, separators=(",", ":")) + "\n")
                stream.flush()
            try:
                os.chmod(_LOG_PATH, 0o600)
            except Exception:
                pass
        return True
    except Exception:
        return False
