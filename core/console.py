"""Console stream configuration for reliable Windows Unicode logging."""

from __future__ import annotations

import sys


def configure_console_utf8(stdout=None, stderr=None) -> int:
    """Reconfigure available text streams; return the number changed."""
    changed = 0
    streams = (
        sys.stdout if stdout is None else stdout,
        sys.stderr if stderr is None else stderr,
    )
    for stream in streams:
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
            changed += 1
        except (OSError, ValueError, TypeError):
            continue
    return changed
