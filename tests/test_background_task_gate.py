"""Cancelling a background task without a report requires confirmation."""

import unittest
from unittest.mock import patch

from actions import background_tasks as task_action


class BackgroundTaskCancelGateTests(unittest.TestCase):
    def test_cancel_waits_for_confirmation(self):
        task = {
            "id": "task-123",
            "title": "Research project",
            "status": "running",
            "agent": "researcher",
            "used": {"seconds": 10},
            "budget": {"minutes": 10, "rounds": 20},
        }

        class FakeEngine:
            def list(self, limit):
                return [task]

            def get(self, task_id):
                return task if task_id == task["id"] else None

            def cancel(self, task_id):
                return True

        engine = FakeEngine()
        with (
            patch("core.tasks.desktop.ensure", return_value=engine),
            patch.object(task_action.confirm, "request", return_value="pending") as gate,
            patch.object(engine, "cancel") as cancel,
        ):
            result = task_action.background_tasks({
                "action": "cancel",
                "task_id": "task-123",
            })
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("discards its unfinished result",
                      gate.call_args.kwargs["detail"])
        cancel.assert_not_called()


if __name__ == "__main__":
    unittest.main()
