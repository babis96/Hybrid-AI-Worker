
import fcntl
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from release_transaction import upgrade

class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.old = self.root / "v1"
        self.new = self.root / "v2"
        self.old.mkdir()
        self.new.mkdir()
        self.pointer = self.root / "current"
        self.pointer.symlink_to(self.old)
        self.events = []
        for name in ("ledger.db", "service-backlog.db"):
            with closing(sqlite3.connect(self.root / name)) as c:
                c.execute("CREATE TABLE records(value INTEGER)")
                c.execute("INSERT INTO records VALUES (450)")
                c.commit()

    def run_upgrade(self, probe, health):
        return upgrade(
            self.pointer, self.new, self.root, probe,
            lambda: self.events.append("stop"),
            lambda: self.events.append("start"),
            health
        )

    def test_success(self):
        result = self.run_upgrade(lambda p: None, lambda: True)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(self.pointer.resolve(), self.new)

    def test_rollback(self):
        with self.assertRaises(ValueError):
            self.run_upgrade(lambda p: None,
                             lambda: self.pointer.resolve() == self.old)
        self.assertEqual(self.pointer.resolve(), self.old)
        self.assertEqual(self.events, ["stop", "start", "stop", "start"])

    def test_schema_rejected(self):
        def probe(copy):
            with closing(sqlite3.connect(copy / "ledger.db")) as c:
                c.execute("ALTER TABLE records ADD COLUMN extra")
                c.commit()
        with self.assertRaises(ValueError):
            self.run_upgrade(probe, lambda: True)
        self.assertEqual(self.events, [])
        self.assertEqual(self.pointer.resolve(), self.old)

    def test_data_isolation(self):
        def probe(copy):
            with closing(sqlite3.connect(copy / "ledger.db")) as c:
                c.execute("DELETE FROM records")
                c.commit()
        self.run_upgrade(probe, lambda: True)
        with closing(sqlite3.connect(self.root / "ledger.db")) as c:
            self.assertEqual(c.execute("SELECT value FROM records").fetchall(), [(450,)])

    def test_concurrent_upgrade_rejected(self):
        path = self.root / "upgrade.lock"
        path.touch(mode=0o600)
        with path.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.run_upgrade(lambda p: None, lambda: True)
        self.assertEqual(self.events, [])
