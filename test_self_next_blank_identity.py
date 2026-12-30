from contextlib import closing
import sqlite3
import unittest

from shared_budget import reserve_in_transaction


class BlankIdentityContract(unittest.TestCase):
    def test_blank_identity_refused_before_writes(self):
        with closing(sqlite3.connect(":memory:")) as db:
            try:
                accepted = reserve_in_transaction(db, "   ")
            except ValueError:
                self.fail("blank identity must return False")
            self.assertFalse(accepted)
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [])

    def test_nonblank_identity_is_reserved_once(self):
        with closing(sqlite3.connect(":memory:")) as db:
            self.assertTrue(reserve_in_transaction(db, "valid"))
            self.assertFalse(reserve_in_transaction(db, "valid"))
