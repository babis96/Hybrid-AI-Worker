import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import upgrade_wal_repair2 as u


class UpgradeTests(unittest.TestCase):
    def test_second_attempt_preserves_both_failures(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "queue.db"
            previous = json.dumps({"status": "FAIL", "repair_attempt": 1})
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE backlog (id TEXT PRIMARY KEY, state TEXT, token TEXT, result TEXT)")
                c.execute("CREATE TABLE self_repair_history (id TEXT, attempt INTEGER, previous_result TEXT, PRIMARY KEY(id,attempt))")
                c.execute("INSERT INTO self_repair_history VALUES ('HW-SD-002',1,'original failure')")
                c.execute("INSERT INTO backlog VALUES ('HW-SD-002','FAIL',NULL,?)", (previous,))
            backup = u.backup(db)
            u.migrate(db, previous)
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT state FROM backlog").fetchone()[0], "PENDING")
                self.assertEqual(c.execute("SELECT attempt FROM self_repair_history ORDER BY attempt").fetchall(),
                                 [(1,), (2,)])
            with sqlite3.connect(backup) as c:
                self.assertEqual(c.execute("SELECT state FROM backlog").fetchone()[0], "FAIL")
            with self.assertRaises(ValueError):
                u.migrate(db, previous)

    def test_missing_first_history_rolls_back(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "queue.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE backlog (id TEXT PRIMARY KEY, state TEXT, token TEXT, result TEXT)")
                c.execute("INSERT INTO backlog VALUES ('HW-SD-002','FAIL',NULL,'old')")
            with self.assertRaises(ValueError):
                u.migrate(db, "old")
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute("SELECT state,result FROM backlog").fetchone(), ("FAIL", "old"))


if __name__ == "__main__":
    unittest.main()
