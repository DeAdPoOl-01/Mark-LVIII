"""Credential files must never be returned to the model as file content."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import file_controller, file_processor


class SensitiveFileReadTests(unittest.TestCase):
    def test_file_controller_refuses_to_read_api_key_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret = root / "api_keys.json"
            secret.write_text('{"api_key":"do-not-disclose"}', encoding="utf-8")
            with patch.object(file_controller, "_SAFE_ROOTS", [root]):
                result = file_controller.file_controller({
                    "action": "read", "path": str(root), "name": secret.name,
                })
            self.assertIn("Read blocked", result)
            self.assertNotIn("do-not-disclose", result)

    def test_file_controller_refuses_to_read_env_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret = root / ".env"
            secret.write_text("API_KEY=do-not-disclose", encoding="utf-8")
            with patch.object(file_controller, "_SAFE_ROOTS", [root]):
                result = file_controller.file_controller({
                    "action": "read", "path": str(root), "name": secret.name,
                })
            self.assertIn("Read blocked", result)
            self.assertNotIn("do-not-disclose", result)

    def test_file_processor_refuses_selected_credential_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "client_secret.json"
            secret.write_text('{"client_secret":"do-not-disclose"}', encoding="utf-8")
            result = file_processor.file_processor({"file_path": str(secret), "action": "read"})
            self.assertIn("Processing blocked", result)
            self.assertNotIn("do-not-disclose", result)


if __name__ == "__main__":
    unittest.main()
