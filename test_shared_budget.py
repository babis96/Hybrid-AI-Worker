from contextlib import closing
import unittest,tempfile,sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from shared_budget import reserve
class SharedBudgetTests(unittest.TestCase):
    def test_concurrent(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'budget.db'
            with ThreadPoolExecutor(max_workers=8) as pool:
                results=list(pool.map(lambda i:reserve(db,str(i)),range(16)))
            self.assertGreaterEqual(sum(results), 2)
            self.assertLessEqual(sum(results), 15)
    def test_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'budget.db'
            with closing(sqlite3.connect(db)) as c, c:
                c.execute('CREATE TABLE budget(day TEXT PRIMARY KEY,used INTEGER NOT NULL)')
                c.execute("INSERT INTO budget VALUES(date('now'),1)")
            self.assertTrue(reserve(db,'new'))
            self.assertTrue(reserve(db,'another'))
            with closing(sqlite3.connect(db)) as c, c:
                self.assertEqual(c.execute('SELECT used FROM budget').fetchone()[0],1)
    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'budget.db'
            self.assertTrue(reserve(db,'same'))
            self.assertFalse(reserve(db,'same'))
            self.assertTrue(reserve(db,'different'))

    def test_caller_cannot_raise_global_cap(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'budget.db'
            with closing(sqlite3.connect(db)) as c, c:
                c.execute('CREATE TABLE budget(day TEXT PRIMARY KEY,used INTEGER NOT NULL)')
                c.execute("INSERT INTO budget VALUES(date('now'),449)")
            self.assertTrue(reserve(db,'last',daily_limit=500))
            self.assertFalse(reserve(db,'overflow',daily_limit=500))
            self.assertFalse(reserve(db,'overflow2',daily_limit=450))
