import json
import tempfile
import unittest
from pathlib import Path

from core.tasks.store import TaskStore, read_json, write_json


class TaskStoreSecurityTests(unittest.TestCase):
    def test_unique_temp_file_does_not_follow_legacy_tmp_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "task.json"
            victim = root / "victim.txt"
            victim.write_text("keep", encoding="utf-8")
            legacy_tmp = root / "task.json.tmp"
            try:
                legacy_tmp.symlink_to(victim)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")

            write_json(target, {"id": "task-1", "status": "running"})

            self.assertEqual(victim.read_text(encoding="utf-8"), "keep")
            self.assertTrue(legacy_tmp.is_symlink())
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["id"], "task-1")

    def test_read_json_ignores_symlinked_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            victim = root / "private.json"
            victim.write_text('{"secret": "do not read"}', encoding="utf-8")
            link = root / "task.json"
            try:
                link.symlink_to(victim)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            self.assertEqual(read_json(link, {"safe": True}), {"safe": True})

    def test_write_json_replaces_symlink_entry_without_following_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            victim = root / "victim.json"
            victim.write_text('{"keep": true}', encoding="utf-8")
            target = root / "task.json"
            try:
                target.symlink_to(victim)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")

            write_json(target, {"id": "task-1"})

            self.assertFalse(target.is_symlink())
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"id": "task-1"})
            self.assertEqual(json.loads(victim.read_text(encoding="utf-8")), {"keep": True})

    def test_store_ignores_symlinked_task_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tasks"
            root.mkdir()
            victim = Path(tmp) / "outside.json"
            victim.write_text('{"id": "task-1", "status": "running"}', encoding="utf-8")
            link = root / "task-1.json"
            try:
                link.symlink_to(victim)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")

            store = TaskStore(root)
            self.assertEqual(store.all(), [])

    def test_task_ids_and_turn_keys_cannot_escape_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TaskStore(Path(tmp) / "tasks")
            for bad_id in ("../outside", "a/b", "a\\b", "", ".."):
                with self.subTest(task_id=bad_id):
                    with self.assertRaises(ValueError):
                        store._path(bad_id)
                    with self.assertRaises(ValueError):
                        store.workdir(bad_id)
            with self.assertRaises(ValueError):
                store._turns_path("task-1", "../../outside")

    def test_store_rejects_symlinked_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            real = base / "real-tasks"
            real.mkdir()
            link = base / "tasks"
            try:
                link.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            with self.assertRaises(ValueError):
                TaskStore(link)

    def test_workdir_rejects_symlinked_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tasks"
            root.mkdir()
            outside = Path(tmp) / "outside"
            outside.mkdir()
            link = root / "task-1"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this runner")
            store = TaskStore(root)
            with self.assertRaises(ValueError):
                store.workdir("task-1")


if __name__ == "__main__":
    unittest.main()
