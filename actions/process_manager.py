"""Safe process inspection and confirmed termination."""

from __future__ import annotations

import json
import os
import psutil

from core import confirm, outcome

_PROTECTED_NAMES = {
    "system", "system idle process", "registry", "smss.exe", "csrss.exe",
    "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe",
    "svchost.exe", "explorer.exe", "dwm.exe",
}


def _snapshot(limit: int = 20) -> list[dict]:
    rows = []
    for proc in psutil.process_iter([
        "pid", "name", "cpu_percent", "memory_percent", "status",
    ]):
        try:
            info = proc.info
            rows.append({
                "pid": int(info.get("pid") or 0),
                "name": str(info.get("name") or "unknown")[:80],
                "cpu_percent": round(float(info.get("cpu_percent") or 0), 1),
                "memory_percent": round(float(info.get("memory_percent") or 0), 1),
                "status": str(info.get("status") or "unknown")[:24],
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    rows.sort(key=lambda row: (row["memory_percent"], row["cpu_percent"]), reverse=True)
    return rows[:max(1, min(int(limit), 50))]


def _request_windows_close(pid: int) -> bool:
    """Post WM_CLOSE to visible top-level windows owned by the target process."""
    if os.name != "nt":
        return False
    try:
        import win32con
        import win32gui
        import win32process

        posted = False

        def _visit(hwnd, _):
            nonlocal posted
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return
                _, owner_pid = win32process.GetWindowThreadProcessId(hwnd)
                if owner_pid == pid:
                    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                    posted = True
            except Exception:
                pass

        win32gui.EnumWindows(_visit, None)
        return posted
    except Exception:
        return False


def _terminate_verified(pid: int, expected_name: str, expected_created: float) -> str:
    try:
        proc = psutil.Process(pid)
        if (proc.name().casefold() != expected_name.casefold()
                or abs(proc.create_time() - expected_created) > 0.01):
            return "Termination cancelled: the PID now belongs to a different process."
        graceful = _request_windows_close(pid)
        if not graceful:
            proc.terminate()
        try:
            proc.wait(timeout=5)
            return f"Process {expected_name} (PID {pid}) closed."
        except psutil.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
            return f"Process {expected_name} (PID {pid}) force-terminated after the grace period."
    except psutil.NoSuchProcess:
        return f"Process {pid} is no longer running."
    except psutil.AccessDenied:
        return f"Access denied while terminating process {pid}."
    except Exception as exc:
        return f"Could not terminate process {pid}: {exc}"


def process_manager(parameters: dict, player=None, speak=None) -> str:
    p = parameters or {}
    action = str(p.get("action", "list")).strip().lower()

    if action == "list":
        limit = p.get("limit", 20)
        try:
            return outcome.untrusted(
                "process-list",
                json.dumps({"processes": _snapshot(limit)}, ensure_ascii=False, indent=2),
            )
        except Exception as exc:
            return f"Process listing failed: {exc}"

    if action != "terminate":
        return "Unknown process-manager action. Use list or terminate."

    try:
        pid = int(p.get("pid"))
    except (TypeError, ValueError):
        return "A valid process ID (PID) is required."
    if pid <= 0 or pid == os.getpid():
        return "That process ID cannot be terminated by this tool."

    try:
        proc = psutil.Process(pid)
        name = proc.name()
        created = proc.create_time()
        if name.casefold() in _PROTECTED_NAMES:
            return f"Termination blocked: {name} is a protected Windows/system process."
        status = proc.status()
        if status == psutil.STATUS_ZOMBIE:
            return f"Process {pid} is already a zombie and cannot be terminated normally."
    except psutil.NoSuchProcess:
        return f"Process {pid} is no longer running."
    except psutil.AccessDenied:
        return f"Access denied while inspecting process {pid}."

    return confirm.request(
        key=f"process-manager:terminate:{pid}",
        title=f"Terminate {name} (PID {pid})",
        detail=(
            f"Process: {name}\nPID: {pid}\n\n"
            "JARVIS will request a graceful window close where supported, wait up to 5 seconds, and may force-terminate it if it remains running. "
            "Unsaved work in that application may be lost."
        ),
        run=lambda: _terminate_verified(pid, name, created),
    )


TOOL = {
    "name": "process_manager",
    "description": (
        "Inspect running processes or terminate one by PID. Listing is read-only. "
        "Termination always requires HUD confirmation, revalidates the PID/name/start time, "
        "and blocks critical Windows processes."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["list", "terminate"]},
            "pid": {"type": "INTEGER", "description": "PID to terminate; required for action=terminate."},
            "limit": {"type": "INTEGER", "description": "Maximum processes to list (1-50)."},
        },
        "required": ["action"],
    },
    "handler": process_manager,
    "tier": "core",
    "brief": "List running processes or safely terminate a selected PID with confirmation.",
}
