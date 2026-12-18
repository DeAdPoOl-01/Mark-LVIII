"""Persistent routine deletion requires an explicit confirmation."""

import unittest
from unittest.mock import patch

from actions import routines as routine_action


class RoutineDeletionGateTests(unittest.TestCase):
    def test_remove_waits_for_confirmation(self):
        class FakeEngine:
            def remove(self, routine_id):
                return True

        engine = FakeEngine()
        with (
            patch("core.routines.desktop.engine", return_value=engine),
            patch.object(routine_action.confirm, "request", return_value="pending") as gate,
            patch.object(engine, "remove") as remove,
        ):
            result = routine_action.routines({"action": "remove", "id": "routine-123"})
        self.assertEqual(result, "pending")
        gate.assert_called_once()
        self.assertIn("routine-123", gate.call_args.kwargs["detail"])
        remove.assert_not_called()


if __name__ == "__main__":
    unittest.main()
