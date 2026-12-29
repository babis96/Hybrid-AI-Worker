import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from backlog import Backlog


class WalRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "queue.db"
        self.queue = Backlog(self.path)

    def test_persistent_mode_and_full_sync(self):
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        with closing(self.queue.connect()) as c:
            self.assertEqual(c.execute("PRAGMA synchronous").fetchone()[0], 2)

    def test_reader_snapshot_does_not_block_writer(self):
        with closing(self.queue.connect()) as c:
            c.execute("BEGIN")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM backlog").fetchone()[0], 0)
            self.queue.add("one", {"fixture": True})
            self.assertEqual(c.execute("SELECT COUNT(*) FROM backlog").fetchone()[0], 0)
            c.commit()
            self.assertEqual(c.execute("SELECT COUNT(*) FROM backlog").fetchone()[0], 1)

    def test_concurrent_writers_and_integrity(self):
        def add(i):
            self.queue.add("task-" + str(i), {"i": i})
        # Keep SQLite WAL growth below the sandbox's 256 KiB file limit.
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(add, range(16)))
        with closing(self.queue.connect()) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM backlog").fetchone()[0], 16)
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_reopen_preserves_task_state(self):
        self.queue.add("one", {"fixture": True})
        other = Backlog(self.path)
        task, _, token = other.claim()
        self.assertEqual(task, "one")
        self.assertTrue(other.finish(task, token, {"status": "PASS"}))
        self.assertEqual(self.queue.completed(), [("one", {"status": "PASS"})])


if __name__ == "__main__":
    unittest.main()
