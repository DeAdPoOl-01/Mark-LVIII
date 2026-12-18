"""Regression test for the early Windows bootstrap path.

This check intentionally parses source instead of importing main.py: importing
the application starts audio/UI/provider initialization and is not appropriate
for a small bootstrap regression test.
"""
import ast
import unittest
from pathlib import Path


class MainBootstrapTests(unittest.TestCase):
    def test_windows_console_guard_uses_the_imported_sys_alias(self):
        source = (Path(__file__).resolve().parents[1] / "main.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        aliases = {
            alias.asname or alias.name
            for node in tree.body
            if isinstance(node, ast.Import)
            for alias in node.names
            if alias.name == "sys"
        }
        self.assertIn("_sys", aliases)

        guard = next(
            (
                node for node in tree.body
                if isinstance(node, ast.If)
                and isinstance(node.test, ast.Compare)
                and isinstance(node.test.left, ast.Attribute)
                and node.test.left.attr == "platform"
            ),
            None,
        )
        self.assertIsNotNone(guard, "early platform guard was not found")
        self.assertIsInstance(guard.test.left.value, ast.Name)
        self.assertEqual(guard.test.left.value.id, "_sys")


if __name__ == "__main__":
    unittest.main()
