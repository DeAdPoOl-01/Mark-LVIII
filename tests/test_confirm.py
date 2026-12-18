"""Regression tests for the UI-issued confirmation gate."""

import threading
import time
import unittest
from unittest.mock import patch

from core import confirm


class ConfirmationGateTests(unittest.TestCase):
    def setUp(self):
        with confirm._lock:
            confirm._pending = None
        confirm.bind(lambda title, detail, request_id: None, lambda: None)

    def tearDown(self):
        with confirm._lock:
            confirm._pending = None
        confirm.bind(None, None)

    def test_live_request_cannot_be_overwritten(self):
        ran = []
        first = confirm.request(
            "first", "Delete a file", "file.txt",
            lambda: ran.append("first") or "done",
        )
        second = confirm.request(
            "second", "Send a message", "Hello",
            lambda: ran.append("second") or "done",
        )

        self.assertIn("CONFIRMATION_PENDING", first)
        self.assertIn("Another confirmation is already waiting", second)
        self.assertEqual(confirm.pending_title(), "Delete a file")

        confirm.resolve(False, confirm._pending.request_id)
        self.assertEqual(ran, [])

    def test_accepted_request_runs_once_and_reports_result(self):
        completed = threading.Event()
        reports = []

        confirm.request(
            "first", "Restart computer", "Restart Windows",
            lambda: "restart queued",
            report=lambda result: (reports.append(result), completed.set()),
        )
        request_id = confirm._pending.request_id
        confirm.resolve(True, request_id)

        self.assertTrue(completed.wait(2), "confirmation worker did not report")
        self.assertEqual(reports, ["restart queued"])
        self.assertEqual(confirm.pending_title(), "")

    def test_confirmation_decisions_are_audited_without_sensitive_details(self):
        with patch.object(confirm.security_audit, "record") as audit:
            confirm.request(
                "file-delete:C:/Users/example/private.txt",
                "Delete private file",
                "Sensitive message or file content must not be persisted",
                lambda: "deleted",
            )
            request_id = confirm._pending.request_id
            confirm.resolve(False, request_id)

        events = [call.args[0] for call in audit.call_args_list]
        self.assertEqual(events, [
            "confirmation_requested",
            "confirmation_rejected",
        ])
        self.assertTrue(all(call.kwargs["request_id"] == request_id
                            for call in audit.call_args_list))
        self.assertTrue(all(call.kwargs["category"] == "file-delete"
                            for call in audit.call_args_list))
        self.assertNotIn(
            "Sensitive message or file content",
            repr(audit.call_args_list),
        )

    def test_stale_confirmation_response_cannot_resolve_new_request(self):
        ran = []
        confirm.request("first", "First action", "First details", lambda: ran.append("first"))
        stale_id = confirm._pending.request_id
        with confirm._lock:
            confirm._pending.at = time.monotonic() - confirm.TIMEOUT_SECONDS - 1

        confirm.request("second", "Second action", "Second details", lambda: ran.append("second"))
        current_id = confirm._pending.request_id
        confirm.resolve(True, stale_id)

        self.assertEqual(confirm.pending_title(), "Second action")
        self.assertEqual(ran, [])
        confirm.resolve(False, current_id)
        self.assertEqual(ran, [])

    def test_withdraw_consumes_and_audits_the_pending_request(self):
        with patch.object(confirm.security_audit, "record") as audit:
            confirm.request(
                "background-task:cancel:123",
                "Cancel task",
                "Discard unfinished work",
                lambda: "should not run",
            )
            self.assertTrue(confirm.withdraw("background-task:cancel:123"))
            self.assertEqual(confirm.pending_title(), "")
        self.assertEqual(
            audit.call_args.args[0],
            "confirmation_withdrawn",
        )
        self.assertEqual(audit.call_args.kwargs["category"], "background-task")

    def test_headless_mode_refuses_irreversible_action(self):
        ran = []
        confirm.bind(None, None)

        result = confirm.request(
            "headless", "Delete files", "No UI available",
            lambda: ran.append(True) or "deleted",
        )

        self.assertIn("interface is not available", result)
        self.assertEqual(ran, [])


if __name__ == "__main__":
    unittest.main()
