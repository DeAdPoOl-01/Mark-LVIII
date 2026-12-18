"""Submitting text or pressing Enter requires an explicit human decision."""

import unittest
from unittest.mock import patch

from actions import computer_settings as settings


class ComputerSettingsConfirmationTests(unittest.TestCase):
    def test_type_text_with_enter_waits_for_confirmation(self):
        with (
            patch.object(settings, "_PYAUTOGUI", True),
            patch.object(settings.confirm, "request", return_value="pending") as gate,
            patch.object(settings, "type_text") as type_text,
        ):
            result = settings.computer_settings({
                "action": "type_text",
                "value": "A message that must not be sent yet",
                "press_enter": "true",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("A message that must not be sent yet",
                      gate.call_args.kwargs["detail"])
        type_text.assert_not_called()

    def test_enter_key_waits_for_confirmation(self):
        with (
            patch.object(settings, "_PYAUTOGUI", True),
            patch.object(settings.confirm, "request", return_value="pending") as gate,
            patch.object(settings, "press_key") as press_key,
        ):
            result = settings.computer_settings({
                "action": "press_key",
                "value": "enter",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        press_key.assert_not_called()

    def test_closing_window_or_tab_waits_for_confirmation(self):
        for action in ("close_window", "close_tab"):
            with self.subTest(action=action):
                target = patch.object(settings, action)
                with (
                    patch.object(settings, "_PYAUTOGUI", True),
                    patch.object(settings.confirm, "request", return_value="pending") as gate,
                    target as operation,
                ):
                    result = settings.computer_settings({"action": action})
                self.assertEqual(result, "pending")
                gate.assert_called_once()
                self.assertIn("unsaved", gate.call_args.kwargs["detail"].lower())
                operation.assert_not_called()

    def test_delete_and_backspace_keys_wait_for_confirmation(self):
        for key in ("delete", "backspace"):
            with self.subTest(key=key):
                with (
                    patch.object(settings, "_PYAUTOGUI", True),
                    patch.object(settings.confirm, "request", return_value="pending") as gate,
                    patch.object(settings, "press_key") as press_key,
                ):
                    result = settings.computer_settings({
                        "action": "press_key",
                        "value": key,
                    })
                self.assertEqual(result, "pending")
                gate.assert_called_once()
                self.assertIn("remove selected text", gate.call_args.kwargs["detail"])
                press_key.assert_not_called()

    def test_enter_action_alias_waits_for_confirmation(self):
        with (
            patch.object(settings, "_PYAUTOGUI", True),
            patch.object(settings.confirm, "request", return_value="pending") as gate,
            patch.object(settings, "press_enter") as press_enter,
        ):
            result = settings.computer_settings({"action": "enter"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        press_enter.assert_not_called()

    def test_enter_action_preserves_repeat_count_after_confirmation(self):
        with (
            patch.object(settings, "_PYAUTOGUI", True),
            patch.object(settings.confirm, "request", side_effect=lambda **kw: kw["run"]()),
            patch.object(settings, "press_enter") as press_enter,
            patch.dict(settings.ACTION_MAP, {"enter": press_enter}),
        ):
            result = settings.computer_settings({"action": "enter", "times": 3})
        self.assertEqual(result, "enter done.")
        self.assertEqual(press_enter.call_count, 3)


if __name__ == "__main__":
    unittest.main()
