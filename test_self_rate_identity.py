import sqlite3
import unittest
from contextlib import closing
from shared_budget import reserve_rate


class RateIdentityTests(unittest.TestCase):
    def test_invalid_identity_rejected(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.assertTrue(reserve_rate(db, "valid", 1))
            for identity in (None, "", "x" * 257, 12):
                with self.assertRaises(ValueError):
                    reserve_rate(db, identity, 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM api_rate").fetchone()[0], 1)

    def test_valid_identity_and_duplicate(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.assertTrue(reserve_rate(db, "valid", 1))
            self.assertFalse(reserve_rate(db, "valid", 1))

    def test_invalid_token_bound(self):
        with closing(sqlite3.connect(":memory:")) as db:
            with self.assertRaises(ValueError):
                reserve_rate(db, "valid", True)
