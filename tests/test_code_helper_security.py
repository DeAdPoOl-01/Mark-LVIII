"""Code helper never writes generated code outside the user profile."""

import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from actions import code_helper


class CodeHelperPathSecurityTests(unittest.TestCase):
    def test_relative_output_path_stays_under_desktop(self):
        target = code_helper._resolve_save_path("projects/demo.py", "python")
        self.assertEqual(
            target,
            (Path.home() / "Desktop" / "projects" / "demo.py").resolve(),
        )

    def test_absolute_output_outside_user_profile_is_rejected(self):
        outside = Path(Path.home().anchor) / "jarvis-outside-test.py"
        with self.assertRaises(PermissionError):
            code_helper._resolve_save_path(str(outside), "python")

    def test_parent_traversal_outside_user_profile_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            desktop = Path.home() / "Desktop"
            with patch.object(code_helper, "DESKTOP", desktop):
                with self.assertRaises(PermissionError):
                    code_helper._resolve_save_path("../../outside.py", "python")

    def test_output_path_cannot_traverse_a_symlink(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            root = Path(tmp)
            target = root / "real"
            target.mkdir()
            link = root / "linked"
            try:
                link.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            with self.assertRaises(PermissionError):
                code_helper._safe_user_output_path(link / "generated.py")

    def test_save_file_refuses_a_symlinked_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "real.txt"
            target.write_text("keep", encoding="utf-8")
            link = root / "generated.py"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            result = code_helper._save_file(link, "overwrite")
            self.assertIn("Could not save", result)
            self.assertEqual(target.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
