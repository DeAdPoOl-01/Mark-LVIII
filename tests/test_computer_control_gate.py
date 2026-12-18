"""The direct desktop-control path must not bypass confirmation or leak typed text."""

import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from actions import computer_control as control


class ComputerControlGateTests(unittest.TestCase):
    def test_enter_key_requires_confirmation(self):
        with (
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_press") as press,
        ):
            result = control.computer_control({"action": "press", "key": "enter"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        press.assert_not_called()

    def test_risky_visual_click_requires_confirmation(self):
        with (
            patch.object(control, "_screen_find", return_value=(100, 200)),
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_click") as click,
        ):
            result = control.computer_control({
                "action": "screen_click",
                "description": "the Send payment button",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        click.assert_not_called()

    def test_coordinate_click_requires_confirmation_without_context(self):
        with (
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_click") as click,
        ):
            result = control.computer_control({"action": "click", "x": 120, "y": 240})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("120, 240", gate.call_args.kwargs["detail"])
        click.assert_not_called()

    def test_risky_ui_intent_detection_supports_russian_and_uzbek(self):
        self.assertTrue(control._needs_ui_confirmation("Отправить сообщение"))
        self.assertTrue(control._needs_ui_confirmation("To'lovni tasdiqlash"))
        self.assertTrue(control._needs_ui_confirmation("кнопка"))
        self.assertTrue(control._needs_ui_confirmation("OK"))
        self.assertTrue(control._needs_ui_confirmation("Да"))
        self.assertFalse(control._needs_ui_confirmation("Settings"))

    def test_active_input_safety_detects_focused_secret_fields(self):
        view = SimpleNamespace(
            degraded=False,
            elements=[SimpleNamespace(focused=True, protected=True)],
        )
        with patch("core.screenview.look", return_value=view):
            self.assertEqual(control._active_input_safety(), "protected")

    def test_active_input_safety_fails_closed_if_secret_field_focus_is_unknown(self):
        view = SimpleNamespace(
            degraded=False,
            elements=[SimpleNamespace(focused=False, protected=True)],
        )
        with patch("core.screenview.look", return_value=view):
            self.assertEqual(control._active_input_safety(), "protected")

    def test_active_input_safety_accepts_a_verified_non_secret_focus(self):
        view = SimpleNamespace(
            degraded=False,
            elements=[SimpleNamespace(focused=True, protected=False)],
        )
        with patch("core.screenview.look", return_value=view):
            self.assertEqual(control._active_input_safety(), "safe")

    def test_text_confirmation_detects_messaging_browser_and_terminal_windows(self):
        self.assertTrue(control._needs_text_confirmation("Telegram", "Hello"))
        self.assertTrue(control._needs_text_confirmation("Windows Terminal", "echo hello"))
        self.assertTrue(control._needs_text_confirmation("Google Chrome", "search query"))
        self.assertTrue(control._needs_text_confirmation("", "line one\nline two"))
        self.assertFalse(control._needs_text_confirmation("Notepad", "ordinary text"))

    def test_typing_in_messaging_window_requires_confirmation(self):
        message = "Please send this exact message"
        with (
            patch.object(control, "_active_window_title", return_value="Telegram — Alex"),
            patch.object(control, "_active_input_safety", return_value="safe"),
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_type") as type_text,
        ):
            result = control.computer_control({"action": "type", "text": message})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("Telegram", gate.call_args.kwargs["detail"])
        self.assertIn(message, gate.call_args.kwargs["detail"])
        type_text.assert_not_called()

    def test_direct_typing_is_refused_for_a_protected_focused_field(self):
        with (
            patch.object(control, "_active_input_safety", return_value="protected"),
            patch.object(control, "confirm") as confirmation,
            patch.object(control, "_type") as type_text,
        ):
            result = control.computer_control({
                "action": "type",
                "text": "sensitive-value",
            })
        self.assertIn("must type into it manually", str(result))
        confirmation.request.assert_not_called()
        type_text.assert_not_called()

    def test_direct_typing_requires_confirmation_when_focus_cannot_be_verified(self):
        with (
            patch.object(control, "_active_window_title", return_value="Notepad"),
            patch.object(control, "_active_input_safety", return_value="unknown"),
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_type") as type_text,
        ):
            result = control.computer_control({"action": "type", "text": "ordinary text"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        type_text.assert_not_called()

    def test_paste_in_terminal_requires_confirmation(self):
        command = "Remove-Item important.txt"
        with (
            patch.object(control, "_active_window_title", return_value="Windows PowerShell"),
            patch.object(control, "_active_input_safety", return_value="safe"),
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_clipboard_paste") as paste,
        ):
            result = control.computer_control({"action": "paste", "text": command})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn(command, gate.call_args.kwargs["detail"])
        paste.assert_not_called()

    def test_destructive_hotkeys_and_delete_require_confirmation(self):
        for keys in ("alt+f4", "ctrl+w", "shift+delete", "ctrl+enter", "enter"):
            with self.subTest(keys=keys):
                self.assertTrue(control._needs_hotkey_confirmation(keys.split("+")))
        with (
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_hotkey") as hotkey,
        ):
            result = control.computer_control({"action": "hotkey", "keys": "alt+f4"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        hotkey.assert_not_called()

    def test_delete_key_requires_confirmation(self):
        with (
            patch.object(control.confirm, "request", return_value="pending") as gate,
            patch.object(control, "_press") as press,
        ):
            result = control.computer_control({"action": "press", "key": "delete"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        press.assert_not_called()

    def test_typed_text_is_not_written_to_terminal_logs_or_result(self):
        secret = "private text that should not appear in logs"
        output = io.StringIO()
        with (
            patch.object(control, "_active_input_safety", return_value="safe"),
            patch.object(control, "_active_window_title", return_value="Notepad"),
            patch.object(control, "_type", return_value=f"Typed {len(secret)} characters."),
            contextlib.redirect_stdout(output),
        ):
            result = control.computer_control({"action": "type", "text": secret})
        self.assertNotIn(secret, output.getvalue())
        self.assertNotIn(secret, result)
        self.assertIn(str(len(secret)), result)


if __name__ == "__main__":
    unittest.main()
