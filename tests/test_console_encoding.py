"""Windows console output must not crash on Unicode diagnostics."""

import unittest

from core.console import configure_console_utf8


class _FakeStream:
    def __init__(self):
        self.options = None

    def reconfigure(self, **kwargs):
        self.options = kwargs


class ConsoleEncodingTests(unittest.TestCase):
    def test_available_streams_are_configured_for_utf8_with_replacement(self):
        out = _FakeStream()
        err = _FakeStream()
        changed = configure_console_utf8(out, err)
        self.assertEqual(changed, 2)
        self.assertEqual(out.options, {"encoding": "utf-8", "errors": "replace"})
        self.assertEqual(err.options, {"encoding": "utf-8", "errors": "replace"})

    def test_missing_reconfigure_method_is_ignored(self):
        changed = configure_console_utf8(object(), object())
        self.assertEqual(changed, 0)


if __name__ == "__main__":
    unittest.main()
