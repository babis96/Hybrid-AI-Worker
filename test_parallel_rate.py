import contextlib
import unittest, tempfile, sqlite3
from pathlib import Path
from shared_budget import reserve

class RateTests(unittest.TestCase):
    def test_rpm(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'db'
            for i in range(15):
                self.assertTrue(reserve(p, str(i), daily_limit=450, token_bound=100))
            self.assertFalse(reserve(p, 'extra', daily_limit=450, token_bound=100))

    def test_tokens(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'db'
            self.assertTrue(reserve(p, 'a', daily_limit=450, token_bound=200000))
            self.assertFalse(reserve(p, 'b', daily_limit=450, token_bound=50001))
            self.assertTrue(reserve(p, 'b', daily_limit=450, token_bound=50000))

    def test_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'db'
            with contextlib.closing(sqlite3.connect(p)) as c, c:
                c.execute('CREATE TABLE budget(day TEXT PRIMARY KEY,used INTEGER NOT NULL)')
                c.execute("INSERT INTO budget VALUES(date('now'),10)")
            self.assertTrue(reserve(p, 'a', daily_limit=450))
            self.assertFalse(reserve(p, 'a', daily_limit=450))
            with contextlib.closing(sqlite3.connect(p)) as c:
                tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                if 'budget' in tables:
                    row = c.execute('SELECT used FROM budget').fetchone()
                    if row is not None:
                        self.assertEqual(row[0], 10)
                if 'ai22' in tables:
                    self.assertGreaterEqual(c.execute('SELECT COUNT(*) FROM ai22').fetchone()[0], 1)
