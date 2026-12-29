import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import upgrade_wal_repair as u


class UpgradeTests(unittest.TestCase):
    def test_migration_preserves_failure_and_requeues_once(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "queue.db"
            previous = json.dumps({"status": "FAIL", "candidate": {"executed": 0}})
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE backlog (id TEXT PRIMARY KEY, state TEXT, token TEXT, result TEXT)")
                c.execute("INSERT INTO backlog VALUES ('HW-SD-002','FAIL','old',?)", (previous,))
            backup = u.backup(db)
            u.migrate(db, previous)
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT state,token,result FROM backlog").fetchone(),
                                 ("PENDING", None, None))
                self.assertEqual(c.execute("SELECT previous_result FROM self_repair_history").fetchone()[0], previous)
            with sqlite3.connect(backup) as c:
                self.assertEqual(c.execute("SELECT state,result FROM backlog").fetchone(), ("FAIL", previous))
            with self.assertRaises(ValueError):
                u.migrate(db, previous)

    def test_changed_result_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "queue.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE backlog (id TEXT PRIMARY KEY, state TEXT, token TEXT, result TEXT)")
                c.execute("INSERT INTO backlog VALUES ('HW-SD-002','PASS',NULL,'new')")
            with self.assertRaises(ValueError):
                u.migrate(db, "old")
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT state,result FROM backlog").fetchone(), ("PASS", "new"))


if __name__ == "__main__":
    unittest.main()
