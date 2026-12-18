"""Regression tests for the real Windows desktop smoke-test inventory."""

import unittest
from pathlib import Path


class WindowsSmokeTestInventoryTests(unittest.TestCase):
    def test_smoke_test_checks_the_qt_binding_used_by_the_application(self):
        source = (Path(__file__).resolve().parents[1] / "tools" / "windows_smoke_test.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('"PyQt6"', source)
        self.assertNotIn('"PySide6"', source)

    def test_smoke_test_keeps_audio_fallback_optional(self):
        source = (Path(__file__).resolve().parents[1] / "tools" / "windows_smoke_test.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('"sounddevice"', source)
        self.assertIn('"pyaudio"', source)
        self.assertIn('elif modules["pyaudio"]:', source)


if __name__ == "__main__":
    unittest.main()
