"""Read-only diagnostics never reveal secret values or mutate configuration."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import diagnostics


class DiagnosticsTests(unittest.TestCase):
    def test_api_key_configuration_is_reported_as_presence_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            config.mkdir()
            secret = "do-not-print-this-api-key"
            (config / "api_keys.json").write_text(
                json.dumps({"gemini_api_key": secret}),
                encoding="utf-8",
            )
            with patch.object(diagnostics, "BASE_DIR", root):
                report = diagnostics.run_diagnostics()
        serialized = json.dumps(report)
        self.assertTrue(report["capabilities"]["api_config_present"])
        self.assertNotIn(secret, serialized)
        self.assertIn("remote_tls_pair_valid",
                      report["capabilities"])

    def test_missing_tls_pair_is_not_reported_as_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(diagnostics, "BASE_DIR", root):
                report = diagnostics.run_diagnostics()
        self.assertFalse(report["capabilities"]["remote_tls_pair_present"])
        self.assertFalse(report["capabilities"]["remote_tls_pair_valid"])
        self.assertFalse(report["readiness"]["remote_dashboard_tls"])

    def test_tool_returns_machine_readable_json(self):
        result = diagnostics.diagnostics({})
        parsed = json.loads(result)
        self.assertEqual(parsed["application"], "MARK-LVIII")
        self.assertIn("warnings", parsed)


if __name__ == "__main__":
    unittest.main()
