"""Generated file-processor outputs must not replace prior results."""

import tempfile
import unittest
from pathlib import Path

from actions import file_processor


class OutputPathSafetyTests(unittest.TestCase):
    def test_existing_output_gets_a_new_unique_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "recording.wav"
            source.write_bytes(b"input")
            existing = root / "recording_trimmed.wav"
            existing.write_bytes(b"keep this")
            chosen = file_processor._output_path(source, "trimmed", ".wav")
            self.assertEqual(chosen.name, "recording_trimmed_1.wav")
            self.assertEqual(existing.read_bytes(), b"keep this")
            self.assertFalse(chosen.exists())


if __name__ == "__main__":
    unittest.main()
