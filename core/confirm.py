"""
core/confirm.py — a confirmation the model cannot forge.

THE PROBLEM WITH THE OLD GATE
    computer_settings guarded shutdown and restart like this:

        confirmed = str(params.get("confirmed", "")).lower()
        if confirmed not in ("yes", "true", "1", "confirm"):
            return "Please confirm by calling again with confirmed=yes."

    `confirmed` is a tool parameter, which means the *model* writes it. Nothing
    stops it from sending confirmed=yes on the first call, and nothing checks
    that a human was ever involved. It is a convention, not a gate — and its
    coverage was two actions, so deleting files and switching off the WiFi the
    assistant is talking over went through with no gate at all.

THE DESIGN HERE
    The confirmation token is issued by the *interface*, never by the model:

      1. An action calls `request(...)` with a callable that does the real work.
      2. This module hands the UI a banner with CONFIRM / CANCEL and returns
         IMMEDIATELY with a sentence for the model to say out loud.
      3. If — and only if — the user presses CONFIRM, the UI calls `resolve()`,
         which runs the stored callable off the Qt thread.

    Nothing blocks. The model keeps talking while the banner is up, so this
    costs no latency at all; in fact it is cheaper than the old gate, which
    burned two tool round trips (reject, then re-call) on every shutdown.

WHAT BELONGS HERE AND WHAT DOES NOT
    Only genuinely irreversible things. Anything that can be reversed should be
    done at once and pushed onto core/undo.py instead — undo is faster than a
    question, and an assistant that asks before every action is one nobody uses.
"""

from __future__ import annotations

import threading
import time
import uuid

from core import security_audit
from dataclasses import dataclass
from typing import Callable, Optional

# A pending confirmation is abandoned after this long. Chosen to outlast a
# normal "hang on, let me look at the screen" pause without leaving a live
# shutdown button sitting on the HUD for the rest of the day.
TIMEOUT_SECONDS = 90.0


@dataclass
class _Pending:
    key:     str
    title:   str
    detail:  str
    run:     Callable[[], str]
    at:      float
    request_id: str
    # Plugins written for Torvis (the same file runs in both) pass these:
    # what to do with the result once it ran, and what to do when it is
    # cancelled, expires or cannot be asked - a caller waiting on the answer
    # (plugins/screen_agent) is released at once.
    report:    Optional[Callable[[str], None]] = None
    on_cancel: Optional[Callable[[], None]] = None


_pending: Optional[_Pending] = None
_lock = threading.Lock()

# Set once at startup by main.py. Signature: (title, detail) -> None for show,
# and () -> None for hide. Both are marshalled onto the Qt thread by the UI.
_show_cb: Optional[Callable[[str, str, str], None]] = None
_hide_cb: Optional[Callable[[], None]] = None
_log_cb:  Optional[Callable[[str], None]] = None


def bind(show, hide, log=None) -> None:
    """Wire this module to the HUD. Called once from main.py at startup."""
    global _show_cb, _hide_cb, _log_cb
    _show_cb, _hide_cb, _log_cb = show, hide, log


def _log(msg: str) -> None:
    if _log_cb:
        try:
            _log_cb(msg)
        except Exception:
            pass


def _call(fn, *args) -> None:
    if fn is None:
        return
    try:
        fn(*args)
    except Exception as e:
        print(f"[Confirm] callback failed: {type(e).__name__}: {e}")


def request(key: str, title: str, detail: str, run: Callable[[], str],
            report: Optional[Callable[[str], None]] = None,
            on_cancel: Optional[Callable[[], None]] = None,
            always: Optional[Callable[[], None]] = None,
            on_behalf: bool = False) -> str:
    """Park an irreversible action behind the on-screen gate.

    The audit trail stores only event metadata and an opaque request ID. It
    deliberately excludes the title, detail, path and action payload.
    """
    global _pending

    request_id = uuid.uuid4().hex
    category = key.split(":", 1)[0] if key else "unknown"

    if _show_cb is None:
        security_audit.record(
            "confirmation_unavailable", request_id=request_id, category=category
        )
        _call(on_cancel)
        return (f"I cannot confirm '{title}' right now because the interface is "
                f"not available, so I have not done it.")

    expired = None
    blocked_title = ""
    now = time.monotonic()
    with _lock:
        if _pending is not None:
            if now - _pending.at <= TIMEOUT_SECONDS:
                blocked_title = _pending.title
            else:
                expired = _pending
                _pending = None

        if not blocked_title:
            pending = _Pending(
                key=key, title=title, detail=detail,
                run=run, at=now, request_id=request_id,
                report=report, on_cancel=on_cancel,
            )
            _pending = pending

    if blocked_title:
        security_audit.record(
            "confirmation_blocked_pending",
            request_id=request_id,
            category=category,
        )
        return (
            f"Another confirmation is already waiting for the user "
            f"({blocked_title}). Do not start this action yet; wait "
            f"for the user to confirm or cancel the pending request."
        )

    if expired is not None:
        security_audit.record(
            "confirmation_expired",
            request_id=expired.request_id,
            category=expired.key.split(":", 1)[0] if expired.key else "unknown",
        )
        _log(f"SYS: Confirmation expired — {expired.title}")
        _call(expired.on_cancel)

    try:
        _show_cb(title, detail, request_id)
    except Exception as e:
        with _lock:
            if _pending is pending:
                _pending = None
        security_audit.record(
            "confirmation_ui_failed", request_id=request_id, category=category
        )
        _call(on_cancel)
        return f"Could not ask for confirmation: {e}. Nothing was done."

    security_audit.record(
        "confirmation_requested", request_id=request_id, category=category
    )
    _log(f"SYS: Awaiting confirmation — {title}")
    return (
        f"[CONFIRMATION_PENDING] I have put a confirmation on screen for: {title}. "
        f"Say ONE short sentence in the user's own language telling them you need "
        f"them to confirm it on the HUD before you do it. Do not claim it is done."
    )

def resolve(accepted: bool, request_id: str) -> None:
    """Consume only the exact confirmation currently shown to the user.

    The request ID travels with the HUD button event. A delayed click from an
    expired or replaced banner must never approve a newer pending action.
    """
    global _pending

    with _lock:
        stale = _pending is None or not request_id or _pending.request_id != request_id
        if stale:
            p = None
        else:
            p, _pending = _pending, None

    if stale:
        security_audit.record(
            "confirmation_stale_response",
            request_id=request_id or "missing",
            category="unknown",
        )
        return

    if _hide_cb:
        try:
            _hide_cb()
        except Exception:
            pass

    category = p.key.split(":", 1)[0] if p.key else "unknown"
    if time.monotonic() - p.at > TIMEOUT_SECONDS:
        security_audit.record(
            "confirmation_expired", request_id=p.request_id, category=category
        )
        _log(f"SYS: Confirmation expired — {p.title}")
        _call(p.on_cancel)
        return

    if not accepted:
        security_audit.record(
            "confirmation_rejected", request_id=p.request_id, category=category
        )
        _log(f"SYS: Cancelled — {p.title}")
        _call(p.on_cancel)
        return

    security_audit.record(
        "confirmation_accepted", request_id=p.request_id, category=category
    )

    def _worker():
        try:
            result = p.run() or "Done."
            security_audit.record(
                "confirmation_execution_succeeded",
                request_id=p.request_id,
                category=category,
            )
            _log(f"SYS: Confirmed — {p.title}. {result}")
        except Exception as e:
            result = f"It failed: {e}"
            security_audit.record(
                "confirmation_execution_failed",
                request_id=p.request_id,
                category=category,
            )
            _log(f"ERR: {p.title} failed — {e}")
        _call(p.report, str(result))

    threading.Thread(target=_worker, daemon=True,
                     name=f"confirm-{category}").start()

def pending_title() -> str:
    """'' when nothing is waiting. Lets an action avoid stacking two banners."""
    with _lock:
        if _pending is None:
            return ""
        if time.monotonic() - _pending.at > TIMEOUT_SECONDS:
            return ""
        return _pending.title


def withdraw(key: str) -> bool:
    """Take a waiting question of this `key` off the screen without running
    it (its asker stopped). True when there was one."""
    global _pending
    with _lock:
        if _pending is None or _pending.key != key:
            return False
        p = _pending
        _pending = None
    security_audit.record(
        "confirmation_withdrawn",
        request_id=p.request_id,
        category=p.key.split(":", 1)[0] if p.key else "unknown",
    )
    if _hide_cb:
        try:
            _hide_cb()
        except Exception:
            pass
    return True


def pending_since() -> Optional[float]:
    """When (time.monotonic) the waiting question was put on screen, or None.
    An answer that is not a press - a gesture - must have begun after it."""
    with _lock:
        if _pending is None or time.monotonic() - _pending.at > TIMEOUT_SECONDS:
            return None
        return _pending.at
