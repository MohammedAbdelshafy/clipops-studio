"""Project deletion must not race a worker or reuse of the same project ID."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

import pilot


class ProjectDeleteLockingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "projects"
        self.root.mkdir(mode=0o700)
        self.job = "a" * 32
        self.project = self.root / self.job
        self.project.mkdir(mode=0o700)
        pilot.save_json(self.project / pilot.PROJECT_FILE, {"id": self.job})

    def test_cross_process_worker_cannot_acquire_during_purge_rename(self):
        """Probe exactly the old unlocked gap before the project is renamed."""
        entered, resume = Event(), Event()
        rename = Path.rename

        def pause_rename(source, target):
            if source == self.project and Path(target).name.startswith(".purge-"):
                entered.set()
                if not resume.wait(8):
                    raise AssertionError("Purge was not released")
            return rename(source, target)

        child = """
import sys
import pilot
directory = pilot.project_dir(sys.argv[1], sys.argv[2])
try:
    with pilot.lock(directory, '.worker'):
        print('acquired')
except ValueError as exc:
    if 'busy' not in str(exc):
        raise
    print('busy')
    sys.exit(23)
"""
        with patch.object(Path, "rename", pause_rename), ThreadPoolExecutor(max_workers=1) as pool:
            deleting = pool.submit(pilot.purge_project, self.root, self.job)
            try:
                self.assertTrue(entered.wait(5), "Purge did not reach the rename")
                result = subprocess.run([sys.executable, "-c", child, str(self.root), self.job],
                                        cwd=Path(pilot.__file__).parent, capture_output=True, text=True, timeout=8)
                self.assertEqual(result.returncode, 23, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), "busy")
                self.assertTrue(self.project.is_dir())
            finally:
                resume.set()
                deleting.result(timeout=8)
        self.assertFalse(self.project.exists())

    def test_same_id_cannot_be_recreated_until_purge_finishes(self):
        """Hold purge after rename to expose same-ID creation during deletion."""
        entered, resume = Event(), Event()
        remove_tree = shutil.rmtree

        def pause_remove(path, *args, **kwargs):
            if Path(path).name.startswith(".purge-"):
                entered.set()
                if not resume.wait(8):
                    raise AssertionError("Purge was not released")
            return remove_tree(path, *args, **kwargs)

        source = Path(self.temp.name) / "source.mp4"
        source.write_bytes(b"private synthetic placeholder")
        with patch.object(shutil, "rmtree", pause_remove), \
             patch.object(pilot.pilot_qc, "validate_source", return_value={
                 "duration": 20.0, "dimensions": [1920, 1080], "has_audio": True}), \
             ThreadPoolExecutor(max_workers=1) as pool:
            deleting = pool.submit(pilot.purge_project, self.root, self.job)
            try:
                self.assertTrue(entered.wait(5), "Purge did not reach cleanup")
                with self.assertRaisesRegex(ValueError, "busy"):
                    pilot.create_project(source, self.root, job_id=self.job, rights=True, visual_only=True)
            finally:
                resume.set()
                deleting.result(timeout=8)
        self.assertFalse(self.project.exists())

    def test_missing_project_is_not_revived_by_a_stale_worker_path(self):
        directory = pilot.project_dir(self.root, self.job)
        pilot.purge_project(self.root, self.job)
        with self.assertRaises(FileNotFoundError):
            with pilot.lock(directory, ".worker"):
                self.fail("A deleted project cannot acquire a worker lease")

    def test_cleanup_error_is_not_reported_as_successful_purge(self):
        with patch.object(shutil, "rmtree", side_effect=FileNotFoundError("cleanup failed")):
            with self.assertRaisesRegex(FileNotFoundError, "cleanup failed"):
                pilot.purge_project(self.root, self.job)
        self.assertEqual(len(list(self.root.glob(".purge-*"))), 1)

    def test_distinct_projects_have_independent_worker_leases(self):
        second = self.root / ("b" * 32)
        second.mkdir(mode=0o700)
        with pilot.lock(self.project, ".worker"), pilot.lock(second, ".worker"):
            self.assertTrue(self.project.is_dir())
            self.assertTrue(second.is_dir())

    def test_waiting_worker_rejects_a_replaced_project_directory(self):
        entered = Event()
        exclusive = pilot._exclusive_lock

        @contextmanager
        def observe_wait(fd, *, wait=False):
            if wait:
                entered.set()
            with exclusive(fd, wait=wait):
                yield

        def wait_for_worker():
            with pilot.lock(self.project, ".worker", wait=True):
                return "acquired"

        with ThreadPoolExecutor(max_workers=1) as pool:
            with pilot.lock(self.project, ".worker"):
                with patch.object(pilot, "_exclusive_lock", observe_wait):
                    worker = pool.submit(wait_for_worker)
                    self.assertTrue(entered.wait(5), "Worker did not start waiting")
                    self.project.rename(self.root / "old-project")
                    self.project.mkdir(mode=0o700)
            with self.assertRaisesRegex(FileNotFoundError, "removed or replaced"):
                worker.result(timeout=8)


if __name__ == "__main__":
    unittest.main()
