from contextlib import closing
import sqlite3
import unittest

from shared_budget import reserve_in_transaction


class CorruptBudgetContract(unittest.TestCase):
    def test_invalid_legacy_usage_fails_closed(self):
        outcomes = []
        for used in ("corrupt", 1.5, -1):
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute("CREATE TABLE budget(day TEXT PRIMARY KEY, used INTEGER NOT NULL)")
                db.execute("INSERT INTO budget VALUES (date('now'), ?)", (used,))
                try:
                    accepted = reserve_in_transaction(db, "new")
                except (TypeError, ValueError):
                    accepted = "exception"
                outcomes.append(accepted)
                exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='ai22'").fetchone()
                if exists:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM ai22").fetchone()[0], 0)
        self.assertEqual(outcomes, [False, False, False])

    def test_valid_legacy_usage_still_counts(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE budget(day TEXT PRIMARY KEY, used INTEGER NOT NULL)")
            db.execute("INSERT INTO budget VALUES (date('now'), 3)")
            self.assertFalse(reserve_in_transaction(db, "new", daily_limit=3))
