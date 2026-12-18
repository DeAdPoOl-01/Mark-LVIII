"""The message action must defer all external sending to the human gate."""

import contextlib
import io
import unittest
from unittest.mock import patch

from actions import send_message as send_action


class _Player:
    def write_log(self, message):
        pass


class SendMessageGateTests(unittest.TestCase):
    def test_message_is_not_sent_before_hud_confirmation(self):
        output = io.StringIO()
        with (
            patch.object(send_action, "_PYAUTOGUI", True),
            patch.object(send_action.confirm, "request", return_value="pending") as gate,
            patch.object(send_action.threading, "Thread") as thread,
            contextlib.redirect_stdout(output),
        ):
            result = send_action.send_message(
                {
                    "receiver": "Alice",
                    "message_text": "A private message body",
                    "platform": "Telegram",
                },
                player=_Player(),
            )

        self.assertEqual(result, "pending")
        gate.assert_called_once()
        kwargs = gate.call_args.kwargs
        self.assertEqual(kwargs["title"], "Send Telegram message")
        self.assertIn("Alice", kwargs["detail"])
        self.assertIn("A private message body", kwargs["detail"])
        self.assertTrue(callable(kwargs["run"]))
        self.assertTrue(callable(kwargs["report"]))
        thread.assert_not_called()
        self.assertNotIn("A private message body", output.getvalue())


if __name__ == "__main__":
    unittest.main()
