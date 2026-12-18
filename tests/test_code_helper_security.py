"""Code helper never writes generated code outside the user profile."""

import tempfile
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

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

    def test_explain_local_file_requires_ai_sharing_confirmation(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            source = Path(tmp) / "module.py"
            source.write_text("print('private project code')", encoding="utf-8")
            with (
                patch.object(code_helper.confirm, "request", return_value="pending") as gate,
                patch.object(code_helper, "_explain_action") as explain,
            ):
                result = code_helper.code_helper({
                    "action": "explain",
                    "file_path": str(source),
                })
            self.assertEqual(result, "pending")
            gate.assert_called_once()
            self.assertIn("configured AI provider", gate.call_args.kwargs["detail"])
            explain.assert_not_called()

    def test_explain_rejects_source_outside_user_profile(self):
        outside = Path(Path.home().anchor) / "jarvis-external-source.py"
        with patch.object(code_helper, "_explain_action") as explain:
            result = code_helper.code_helper({
                "action": "explain",
                "file_path": str(outside),
            })
        self.assertIn("inside your user profile", result)
        explain.assert_not_called()

    def test_screen_debug_requires_confirmation_before_cloud_sharing(self):
        with (
            patch.object(code_helper.confirm, "request", return_value="pending") as gate,
            patch.object(code_helper, "_screen_debug_action") as screen_debug,
        ):
            result = code_helper.code_helper({"action": "screen_debug"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("send the screenshot", gate.call_args.kwargs["detail"])
        self.assertIn("confidential", gate.call_args.kwargs["detail"])
        screen_debug.assert_not_called()

    def test_screenshot_is_created_as_a_new_file(self):
        class FakeScreenshot:
            def save(self, stream, format):
                self.assert_format = format
                stream.write(b"PNG-DATA")

        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            root = Path(tmp)
            fake = SimpleNamespace(screenshot=lambda: FakeScreenshot())
            with (
                patch.object(Path, "home", return_value=root),
                patch.dict(sys.modules, {"pyautogui": fake}),
                patch.object(code_helper.time, "time_ns", return_value=123),
                patch.object(code_helper.secrets, "token_hex", return_value="abcdef12"),
            ):
                path = code_helper._take_screenshot()
            self.assertIsNotNone(path)
            self.assertEqual(path.read_bytes(), b"PNG-DATA")
            self.assertEqual(path.parent, root / "Desktop")
            path.unlink()

    def test_screenshot_creation_does_not_follow_a_preexisting_symlink(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
            root = Path(tmp)
            desktop = root / "Desktop"
            desktop.mkdir()
            victim = root / "victim.txt"
            victim.write_text("keep", encoding="utf-8")
            link = desktop / "jarvis_debug_123_abcdef12.png"
            try:
                link.symlink_to(victim)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            fake = SimpleNamespace(screenshot=lambda: None)
            with (
                patch.object(Path, "home", return_value=root),
                patch.dict(sys.modules, {"pyautogui": fake}),
                patch.object(code_helper.time, "time_ns", return_value=123),
                patch.object(code_helper.secrets, "token_hex", return_value="abcdef12"),
            ):
                result = code_helper._take_screenshot()
            self.assertIsNone(result)
            self.assertEqual(victim.read_text(encoding="utf-8"), "keep")

    def test_save_file_refuses_a_symlinked_destination(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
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
