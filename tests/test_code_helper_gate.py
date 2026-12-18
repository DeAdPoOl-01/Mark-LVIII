"""Code helper must ask before executing arbitrary project code."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import code_helper


class CodeHelperExecutionGateTests(unittest.TestCase):
    def test_read_refuses_secret_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret = root / "api_keys.json"
            secret.write_text('{"api_key":"do-not-disclose"}', encoding="utf-8")
            with patch.object(code_helper.Path, "home", return_value=root):
                content, error = code_helper._read_file(str(secret))
            self.assertEqual(content, "")
            self.assertIn("protected", error.lower())
            self.assertNotIn("do-not-disclose", error)

    def test_read_refuses_files_outside_user_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "source.py"
            outside.write_text("print('private')", encoding="utf-8")
            with patch.object(code_helper.Path, "home", return_value=Path(tmp) / "other-home"):
                content, error = code_helper._read_file(str(outside))
            self.assertEqual(content, "")
            self.assertIn("outside your user profile", error.lower())

    def test_run_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "script.py"
            path.write_text("print('not yet')", encoding="utf-8")
            with (
                patch.object(code_helper.confirm, "request", return_value="pending") as gate,
                patch.object(code_helper, "_run_action") as run,
            ):
                result = code_helper.code_helper({
                    "action": "run",
                    "file_path": str(path),
                })
            self.assertEqual(result, "pending")
            gate.assert_called_once()
            self.assertIn(str(path), gate.call_args.kwargs["detail"])
            run.assert_not_called()

    def test_edit_existing_file_waits_for_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "existing.py"
            path.write_text("print('old')", encoding="utf-8")
            with (
                patch.object(code_helper.confirm, "request", return_value="pending") as gate,
                patch.object(code_helper, "_edit_action") as edit,
            ):
                result = code_helper.code_helper({
                    "action": "edit",
                    "file_path": str(path),
                    "description": "change the output",
                })
            self.assertEqual(result, "pending")
            gate.assert_called_once()
            self.assertIn(path.name, gate.call_args.kwargs["detail"])
            edit.assert_not_called()

    def test_write_existing_output_waits_for_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "existing.py"
            target.write_text("print('old')", encoding="utf-8")
            with (
                patch.object(code_helper, "DESKTOP", root),
                patch.object(code_helper.confirm, "request", return_value="pending") as gate,
                patch.object(code_helper, "_write_action") as write,
            ):
                result = code_helper.code_helper({
                    "action": "write",
                    "description": "create a script",
                    "output_path": "existing.py",
                    "language": "python",
                })
            self.assertEqual(result, "pending")
            gate.assert_called_once()
            write.assert_not_called()

    def test_build_requires_confirmation(self):
        with (
            patch.object(code_helper.confirm, "request", return_value="pending") as gate,
            patch.object(code_helper, "_build") as build,
        ):
            result = code_helper.code_helper({
                "action": "build",
                "description": "create a small utility",
                "language": "python",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
