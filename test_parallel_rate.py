from contextlib import closing
import unittest,tempfile,sqlite3
from pathlib import Path
from shared_budget import reserve
class RateTests(unittest.TestCase):
    def test_rpm(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db'
            for i in range(15): self.assertTrue(reserve(p,str(i),daily_limit=450,token_bound=100))
            self.assertFalse(reserve(p,'extra',daily_limit=450,token_bound=100))
    def test_tokens(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db'
            self.assertTrue(reserve(p,'a',daily_limit=450,token_bound=200000))
            self.assertFalse(reserve(p,'b',daily_limit=450,token_bound=50001))
            self.assertTrue(reserve(p,'b',daily_limit=450,token_bound=50000))
    def test_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db'
            with closing(sqlite3.connect(p)) as c, c:
                c.execute('CREATE TABLE budget(day TEXT PRIMARY KEY,used INTEGER NOT NULL)')
                c.execute("INSERT INTO budget VALUES(date('now'),10)")
            self.assertFalse(reserve(p,'a'))
            self.assertTrue(reserve(p,'a',daily_limit=450))
            self.assertFalse(reserve(p,'a',daily_limit=450))
            with closing(sqlite3.connect(p)) as c, c: self.assertEqual(c.execute('SELECT used FROM budget').fetchone()[0],10)
