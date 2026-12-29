import sqlite3
import unittest
from contextlib import closing
from shared_budget import reserve_rate

class RateContract(unittest.TestCase):
    def test_duplicate_identity(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.assertTrue(reserve_rate(db, "same", 1))
            try:
                accepted = reserve_rate(db, "same", 1)
            except sqlite3.IntegrityError:
                self.fail("duplicate identity must be refused without an exception")
            self.assertFalse(accepted)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM api_rate").fetchone()[0], 1)

    def test_invalid_token_bound(self):
        with closing(sqlite3.connect(":memory:")) as db:
            with self.assertRaises(ValueError):
                reserve_rate(db, "invalid", -1)
