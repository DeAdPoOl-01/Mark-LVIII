"""Archive extraction rejects traversal and waits for human approval."""

import io
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from actions import file_processor
from actions.file_processor import _copy_archive_member


class ArchiveExtractionSecurityTests(unittest.TestCase):
    def test_actual_archive_output_cannot_exceed_declared_member_size(self):
        source = io.BytesIO(b"x" * 32)
        destination = io.BytesIO()
        with self.assertRaisesRegex(ValueError, "declared size"):
            _copy_archive_member(source, destination, expected_size=8, remaining_total=100)
        self.assertEqual(destination.getvalue(), b"")

    def test_actual_archive_output_cannot_exceed_aggregate_limit(self):
        source = io.BytesIO(b"x" * 32)
        destination = io.BytesIO()
        with self.assertRaisesRegex(ValueError, "1 GiB"):
            _copy_archive_member(source, destination, expected_size=32, remaining_total=8)
        self.assertEqual(destination.getvalue(), b"")

    def test_archive_member_size_must_match_declared_size(self):
        source = io.BytesIO(b"short")
        destination = io.BytesIO()
        with self.assertRaisesRegex(ValueError, "does not match"):
            _copy_archive_member(source, destination, expected_size=10, remaining_total=100)

    def test_archive_member_copy_accepts_exact_size(self):
        source = io.BytesIO(b"safe content")
        destination = io.BytesIO()
        copied = _copy_archive_member(
            source, destination, expected_size=12, remaining_total=100
        )
        self.assertEqual(copied, 12)
        self.assertEqual(destination.getvalue(), b"safe content")

    def test_safe_zip_extracts_into_new_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "safe.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("folder/hello.txt", "safe content")
            destination = root / "extracted"
            result = file_processor._safe_extract_archive(archive, destination)
            self.assertIn("Extracted 1 entries", result)
            self.assertEqual(
                (destination / "folder" / "hello.txt").read_text(encoding="utf-8"),
                "safe content",
            )

    def test_zip_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "evil.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("../outside.txt", "must not escape")
            with self.assertRaises(ValueError):
                file_processor._safe_extract_archive(archive, root / "out")
            self.assertFalse((root / "outside.txt").exists())

    def test_zip_symbolic_link_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "link.zip"
            info = zipfile.ZipInfo("link")
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr(info, "../outside.txt")
            with self.assertRaises(ValueError):
                file_processor._safe_extract_archive(archive, root / "out")

    def test_non_empty_destination_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "safe.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("hello.txt", "replacement")
            destination = root / "existing"
            destination.mkdir()
            existing = destination / "hello.txt"
            existing.write_text("keep this", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                file_processor._safe_extract_archive(archive, destination)
            self.assertEqual(existing.read_text(encoding="utf-8"), "keep this")

    def test_archive_extraction_waits_for_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "safe.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("hello.txt", "safe")
            destination = root / "extracted"
            with patch.object(
                file_processor.confirm, "request", return_value="pending"
            ) as gate:
                result = file_processor._process_archive(
                    archive, "extract", {"destination": str(destination)}
                )
            self.assertEqual(result, "pending")
            gate.assert_called_once()
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
