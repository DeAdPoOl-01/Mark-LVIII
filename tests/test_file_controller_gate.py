"""Destructive file operations must wait for a human HUD confirmation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import file_controller as files


class FileControllerConfirmationTests(unittest.TestCase):
    def test_delete_is_not_performed_before_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "important.txt"
            target.write_text("keep me", encoding="utf-8")

            with (
                patch.object(files, "_SAFE_ROOTS", [root]),
                patch.object(files.confirm, "request", return_value="confirmation pending") as gate,
            ):
                result = files.file_controller({
                    "action": "delete",
                    "path": str(root),
                    "name": target.name,
                })

            self.assertEqual(result, "confirmation pending")
            self.assertTrue(target.exists())
            gate.assert_called_once()
            self.assertIn(target.name, gate.call_args.kwargs["detail"])
            self.assertTrue(callable(gate.call_args.kwargs["run"]))

    def test_write_does_not_replace_existing_file_before_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "notes.txt"
            target.write_text("original contents", encoding="utf-8")
            with (
                patch.object(files, "_SAFE_ROOTS", [root]),
                patch.object(files.confirm, "request", return_value="confirmation pending") as gate,
            ):
                result = files.file_controller({
                    "action": "write",
                    "path": str(root),
                    "name": target.name,
                    "content": "replacement contents",
                    "append": False,
                })
            self.assertEqual(result, "confirmation pending")
            self.assertEqual(target.read_text(encoding="utf-8"), "original contents")
            gate.assert_called_once()
            self.assertIn("current file contents will be replaced",
                          gate.call_args.kwargs["detail"])

    def test_create_file_does_not_overwrite_existing_file_before_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "notes.txt"
            target.write_text("original contents", encoding="utf-8")
            with (
                patch.object(files, "_SAFE_ROOTS", [root]),
                patch.object(files.confirm, "request", return_value="confirmation pending") as gate,
            ):
                result = files.file_controller({
                    "action": "create_file",
                    "path": str(root),
                    "name": target.name,
                    "content": "replacement contents",
                })
            self.assertEqual(result, "confirmation pending")
            self.assertEqual(target.read_text(encoding="utf-8"), "original contents")
            gate.assert_called_once()

    def test_outside_home_scope_is_rejected_before_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "outside.txt"
            target.write_text("keep me", encoding="utf-8")
            with (
                patch.object(files, "_SAFE_ROOTS", [Path(tmp) / "not-the-root"]),
                patch.object(files.confirm, "request") as gate,
            ):
                result = files.file_controller({
                    "action": "delete",
                    "path": str(tmp),
                    "name": target.name,
                })
            self.assertIn("Access denied", result)
            gate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
