"""The direct desktop-control path must not bypass confirmation or leak typed text."""

import contextlib
import io
import unittest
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

    def test_typed_text_is_not_written_to_terminal_logs_or_result(self):
        secret = "private text that should not appear in logs"
        output = io.StringIO()
        with (
            patch.object(control, "_type", return_value=f"Typed {len(secret)} characters."),
            contextlib.redirect_stdout(output),
        ):
            result = control.computer_control({"action": "type", "text": secret})
        self.assertNotIn(secret, output.getvalue())
        self.assertNotIn(secret, result)
        self.assertIn(str(len(secret)), result)


if __name__ == "__main__":
    unittest.main()
