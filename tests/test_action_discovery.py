"""New JARVIS capabilities must be visible to the runtime action registry."""

import unittest
from pathlib import Path

from core.action_loader import discover_actions


class ActionDiscoveryTests(unittest.TestCase):
    def test_diagnostics_and_process_manager_are_discoverable(self):
        root = Path(__file__).resolve().parents[1] / "actions"
        registry = discover_actions(
            root,
            reserved_names=set(),
            logger=lambda _message: None,
        )
        self.assertTrue(registry.has("diagnostics"))
        self.assertTrue(registry.has("process_manager"))


if __name__ == "__main__":
    unittest.main()
