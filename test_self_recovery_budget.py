import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from shared_budget import reserve, reserve_in_transaction


class BudgetRecovery(unittest.TestCase):
    def test_blank_before_writes(self):
        with closing(sqlite3.connect(":memory:")) as db:
            for identity in ("", "  ", None, 12, "x" * 257):
                self.assertFalse(reserve_in_transaction(db, identity))
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [])

    def test_duplicate(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.assertTrue(reserve_in_transaction(db, "one"))
            self.assertFalse(reserve_in_transaction(db, "one"))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai22").fetchone()[0], 1)

    def test_daily_limit(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.assertTrue(reserve_in_transaction(db, "one", daily_limit=1))
            self.assertFalse(reserve_in_transaction(db, "two", daily_limit=1))

    def test_legacy_corruption(self):
        for used in ("corrupt", 1.5, -1):
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute("CREATE TABLE budget(day TEXT PRIMARY KEY, used INTEGER NOT NULL)")
                db.execute("INSERT INTO budget VALUES(date('now'), ?)", (used,))
                self.assertFalse(reserve_in_transaction(db, "one"))

    def test_wrapper(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "quota.db"
            self.assertTrue(reserve(path, "one"))
            self.assertFalse(reserve(path, "one"))

    def test_limits_are_typed(self):
        with closing(sqlite3.connect(":memory:")) as db:
            for options in ({"daily_limit": True}, {"token_bound": True}, {"daily_limit": 0}):
                with self.assertRaises(ValueError):
                    reserve_in_transaction(db, "one", **options)
