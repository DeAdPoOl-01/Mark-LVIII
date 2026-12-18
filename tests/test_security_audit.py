"""Security audit records contain only bounded metadata."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import security_audit


class SecurityAuditTests(unittest.TestCase):
    def test_record_writes_metadata_without_action_details(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "security_audit.jsonl"
            with patch.object(security_audit, "_LOG_PATH", path):
                self.assertTrue(security_audit.record(
                    "confirmation_requested",
                    request_id="opaque-request-id",
                    category="file-delete:C:/Users/private/secret.txt",
                ))
            entry = json.loads(path.read_text(encoding="utf-8").strip())
            self.assertEqual(entry["event"], "confirmation_requested")
            self.assertEqual(entry["request_id"], "opaque-request-id")
            self.assertEqual(entry["category"], "file-delete")
            self.assertEqual(set(entry), {
                "timestamp", "event", "request_id", "category",
            })
            self.assertNotIn("secret.txt", path.read_text(encoding="utf-8"))

    def test_audit_log_rotates_when_size_limit_is_reached(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "security_audit.jsonl"
            with (
                patch.object(security_audit, "_LOG_PATH", path),
                patch.object(security_audit, "_MAX_BYTES", 80),
            ):
                security_audit.record("first_event", request_id="first", category="test")
                security_audit.record("second_event", request_id="second", category="test")
            self.assertTrue(path.exists())
            self.assertTrue(path.with_name(path.name + ".1").exists())


if __name__ == "__main__":
    unittest.main()
