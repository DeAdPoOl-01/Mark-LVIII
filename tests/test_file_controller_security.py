"""Regression tests for file-controller path and credential-store boundaries."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import file_controller


class FileControllerSecurityTests(unittest.TestCase):
    def test_safe_path_rejects_symlink_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "home"
            outside = Path(tmp) / "outside"
            root.mkdir()
            outside.mkdir()
            victim = outside / "victim.txt"
            victim.write_text("keep", encoding="utf-8")
            link = root / "redirect"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")

            with patch.object(file_controller, "_SAFE_ROOTS", [root]):
                self.assertFalse(file_controller._is_safe_path(link / "victim.txt"))

    def test_safe_path_rejects_windows_reparse_point(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            candidate = root / "junction" / "child.txt"
            with (
                patch.object(file_controller, "_SAFE_ROOTS", [root]),
                patch.object(
                    file_controller,
                    "_is_reparse_point",
                    side_effect=lambda path: path.name == "junction",
                ),
            ):
                self.assertFalse(file_controller._is_safe_path(candidate))

    def test_write_refuses_credential_store_without_modifying_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret_dir = root / ".ssh"
            secret_dir.mkdir()
            key = secret_dir / "id_rsa"
            key.write_text("original", encoding="utf-8")

            with patch.object(file_controller, "_SAFE_ROOTS", [root]):
                result = file_controller.write_file(
                    str(root), name=".ssh/id_rsa", content="replacement"
                )

            self.assertIn("Change blocked", result)
            self.assertEqual(key.read_text(encoding="utf-8"), "original")

    def test_copy_refuses_credential_store_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "notes.txt"
            source.write_text("ordinary", encoding="utf-8")
            secret_dir = root / ".ssh"
            secret_dir.mkdir()

            with patch.object(file_controller, "_SAFE_ROOTS", [root]):
                result = file_controller.copy_file(
                    str(root), name="notes.txt", destination=str(secret_dir)
                )

            self.assertIn("Change blocked", result)
            self.assertFalse((secret_dir / "notes.txt").exists())

    def test_rename_refuses_credential_store_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "notes.txt"
            source.write_text("ordinary", encoding="utf-8")

            with patch.object(file_controller, "_SAFE_ROOTS", [root]):
                result = file_controller.rename_file(
                    str(root), name="notes.txt", new_name=".ssh/id_rsa"
                )

            self.assertIn("Change blocked", result)
            self.assertTrue(source.exists())
            self.assertFalse((root / ".ssh" / "id_rsa").exists())


if __name__ == "__main__":
    unittest.main()
