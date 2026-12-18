"""Process management must be read-only by default and confirm termination."""

import unittest
from unittest.mock import patch

from actions import process_manager


class FakeProcess:
    def __init__(self, name="notepad.exe", created=1234.5, status="running"):
        self._name = name
        self._created = created
        self._status = status
        self.terminated = False
        self.killed = False

    def name(self):
        return self._name

    def create_time(self):
        return self._created

    def status(self):
        return self._status

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True

    def wait(self, timeout):
        return 0


class ProcessManagerTests(unittest.TestCase):
    def test_termination_waits_for_confirmation(self):
        proc = FakeProcess()
        with (
            patch.object(process_manager.psutil, "Process", return_value=proc),
            patch.object(process_manager.confirm, "request", return_value="pending") as gate,
        ):
            result = process_manager.process_manager({
                "action": "terminate",
                "pid": 1234,
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("notepad.exe", gate.call_args.kwargs["title"])
        self.assertFalse(proc.terminated)
        self.assertFalse(proc.killed)

    def test_critical_windows_processes_are_blocked(self):
        proc = FakeProcess(name="lsass.exe")
        with (
            patch.object(process_manager.psutil, "Process", return_value=proc),
            patch.object(process_manager.confirm, "request") as gate,
        ):
            result = process_manager.process_manager({
                "action": "terminate",
                "pid": 1234,
            })
        self.assertIn("protected Windows/system process", result)
        gate.assert_not_called()

    def test_pid_reuse_is_detected_before_termination(self):
        proc = FakeProcess(name="calc.exe", created=9999.0)
        with patch.object(process_manager.psutil, "Process", return_value=proc):
            result = process_manager._terminate_verified(1234, "notepad.exe", 1234.5)
        self.assertIn("different process", result)
        self.assertFalse(proc.terminated)
        self.assertFalse(proc.killed)

    def test_listing_is_read_only_and_limits_results(self):
        class Item:
            def __init__(self, pid, name, memory):
                self.info = {
                    "pid": pid,
                    "name": name,
                    "cpu_percent": 1.0,
                    "memory_percent": memory,
                    "status": "running",
                }

        items = [
            Item(1, "small.exe", 1.0),
            Item(2, "large.exe", 20.0),
            Item(3, "medium.exe", 10.0),
        ]
        with patch.object(process_manager.psutil, "process_iter", return_value=items):
            result = process_manager._snapshot(2)
        self.assertEqual([item["name"] for item in result],
                         ["large.exe", "medium.exe"])


if __name__ == "__main__":
    unittest.main()
