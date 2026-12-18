"""Game updater background changes must be explicitly approved."""

import unittest
from unittest.mock import patch

from actions import game_updater as updater


class GameUpdaterConfirmationTests(unittest.TestCase):
    def test_schedule_creation_waits_for_confirmation(self):
        with (
            patch.object(updater.confirm, "request", return_value="pending") as gate,
            patch.object(updater, "_schedule_daily_update") as schedule,
        ):
            result = updater.game_updater({"action": "schedule", "hour": 2, "minute": 30})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("02:30", gate.call_args.kwargs["detail"])
        schedule.assert_not_called()

    def test_auto_shutdown_is_not_armed_without_confirmation(self):
        with (
            patch.object(updater.confirm, "request", return_value="pending") as gate,
            patch.object(updater, "_find_steam_path") as find_steam,
        ):
            result = updater.game_updater({
                "action": "update",
                "platform": "steam",
                "shutdown_when_done": "true",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("shut down this computer automatically",
                      gate.call_args.kwargs["detail"])
        find_steam.assert_not_called()

    def test_install_is_not_started_before_confirmation(self):
        with (
            patch.object(updater.confirm, "request", return_value="pending") as gate,
            patch.object(updater, "_find_steam_path") as find_steam,
        ):
            result = updater.game_updater({
                "action": "install",
                "platform": "steam",
                "game_name": "Example Game",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("download or modify game files",
                      gate.call_args.kwargs["detail"])
        find_steam.assert_not_called()

    def test_windows_scheduled_task_does_not_request_system_privileges(self):
        from types import SimpleNamespace
        with patch.object(
            updater.subprocess, "run",
            return_value=SimpleNamespace(returncode=0, stderr=""),
        ) as run:
            result = updater._schedule_windows(3, 15)
        self.assertIn("scheduled", result.lower())
        command = run.call_args.args[0]
        self.assertNotIn("/RU", command)
        self.assertNotIn("SYSTEM", command)
        self.assertNotIn("HIGHEST", command)

    def test_invalid_schedule_time_is_rejected(self):
        with patch.object(updater.confirm, "request") as gate:
            result = updater.game_updater({"action": "schedule", "hour": 25, "minute": 0})
        self.assertIn("Invalid schedule time", result)
        gate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
