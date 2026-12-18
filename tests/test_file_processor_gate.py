"""Uploaded code files must not execute without a human confirmation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from actions import file_processor


class FileProcessorExecutionGateTests(unittest.TestCase):
    def test_python_execution_waits_for_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "script.py"
            path.write_text("print('not yet')", encoding="utf-8")
            with (
                patch.object(file_processor.confirm, "request", return_value="pending") as gate,
                patch.object(file_processor.subprocess, "run") as run,
            ):
                result = file_processor._process_code(path, "run", {})
            self.assertEqual(result, "pending")
            gate.assert_called_once()
            self.assertIn(path.name, gate.call_args.kwargs["detail"])
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
