"""core/tasks/store.py — tasks on disk, one JSON file each, written atomically.

A task is a small `<id>.json` holding what the task is and where it has got to
(the part the interface reads every couple of seconds), and one or more
`<id>[.<key>].turns.json` files holding model conversations — its checkpoints,
read only by the worker. Keeping them apart means listing tasks never parses a
conversation full of web pages. A research task keeps one conversation per
sub-question, hence the key.

Written through a temporary file and a rename, so a crash or a power cut
mid-write leaves the previous version rather than half of a new one.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import secrets
import shutil
import threading
import time
from pathlib import Path

_MAX_EVENTS = 200
_KEEP_FINISHED = 100


def new_id() -> str:
    return f"t{time.strftime('%m%d')}{secrets.token_hex(3)}"


def write_json(path: Path, data) -> None:
    """Atomically replace JSON with a unique, exclusively created temp file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=1)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    tmp = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        # Antivirus/indexers can briefly hold the destination on Windows.
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def read_json(path: Path, default):
    try:
        path = Path(path)
        if path.is_symlink():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


class TaskStore:
    def __init__(self, root: Path):
        requested_root = Path(root).expanduser().absolute()
        if requested_root.is_symlink() or requested_root.parent.is_symlink():
            raise ValueError("task store root cannot be a symbolic link")
        self.root = requested_root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._tasks: dict[str, dict] = {}
        for path in self.root.glob("*.json"):
            if path.name.endswith(".turns.json") or path.is_symlink():
                continue
            try:
                if not path.resolve().is_relative_to(self.root):
                    continue
            except OSError:
                continue
            data = read_json(path, None)
            if isinstance(data, dict) and data.get("id"):
                tid = str(data["id"])
                if self._valid_component(tid) and path.name == f"{tid}.json":
                    self._tasks[tid] = data

    # ── tasks ────────────────────────────────────────────────────────────────
    @staticmethod
    def _valid_component(value: str) -> bool:
        return bool(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", str(value or "")))

    def _path(self, tid: str) -> Path:
        tid = str(tid or "")
        if not self._valid_component(tid):
            raise ValueError("invalid task ID")
        return self.root / f"{tid}.json"

    def workdir(self, tid: str) -> Path:
        tid = str(tid or "")
        if not self._valid_component(tid):
            raise ValueError("invalid task ID")
        path = self.root / tid
        if path.is_symlink():
            raise ValueError("task work directory cannot be a symbolic link")
        resolved = path.resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError("task work directory escapes the task store")
        return resolved

    def create(self, task: dict) -> dict:
        with self._lock:
            tid = str(task.get("id") or "")
            self._path(tid)  # validate before mutating in-memory state
            self._tasks[tid] = task
            write_json(self._path(tid), task)
            self._prune()
            return json.loads(json.dumps(task))

    def get(self, tid: str) -> dict | None:
        with self._lock:
            t = self._tasks.get(str(tid or ""))
            return json.loads(json.dumps(t)) if t else None

    def mutate(self, tid: str, fn) -> dict | None:
        """Change a task under the lock and write it. `fn(task)` edits in place."""
        with self._lock:
            t = self._tasks.get(tid)
            if t is None:
                return None
            fn(t)
            if len(t.get("events") or []) > _MAX_EVENTS:
                t["events"] = t["events"][-_MAX_EVENTS:]
            write_json(self._path(tid), t)
            return json.loads(json.dumps(t))

    def update(self, tid: str, **fields) -> dict | None:
        return self.mutate(tid, lambda t: t.update(fields))

    def all(self) -> list[dict]:
        with self._lock:
            return sorted((json.loads(json.dumps(t)) for t in self._tasks.values()),
                          key=lambda t: t.get("created", 0))

    # ── checkpoints ──────────────────────────────────────────────────────────
    def _turns_path(self, tid: str, key: str = "") -> Path:
        tid, key = str(tid or ""), str(key or "")
        if not self._valid_component(tid) or (key and not self._valid_component(key)):
            raise ValueError("invalid task ID or turns key")
        return self.root / (f"{tid}.{key}.turns.json" if key else f"{tid}.turns.json")

    def load_turns(self, tid: str, key: str = "") -> list:
        data = read_json(self._turns_path(tid, key), [])
        return data if isinstance(data, list) else []

    def save_turns(self, tid: str, turns: list, key: str = "") -> None:
        write_json(self._turns_path(tid, key), turns)

    # ── housekeeping ─────────────────────────────────────────────────────────
    def _prune(self) -> None:
        """Keep the newest finished tasks; their reports live on regardless."""
        finished = sorted((t for t in self._tasks.values()
                           if t.get("status") in ("done", "failed", "cancelled")),
                          key=lambda t: t.get("created", 0))
        for t in finished[:-_KEEP_FINISHED]:
            tid = t["id"]
            self._tasks.pop(tid, None)
            for p in [self._path(tid)] + list(self.root.glob(f"{tid}.*turns.json")):
                try:
                    p.unlink()
                except OSError:
                    pass
            try:
                shutil.rmtree(self.workdir(tid), ignore_errors=True)
            except ValueError:
                pass
