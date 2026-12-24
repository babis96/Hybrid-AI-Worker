import unittest, tempfile, sqlite3
from pathlib import Path
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from shared_budget import reserve
class QuotaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'ledger.db'
    def test_450_451(self):
        for i in range(450):
            with patch('shared_budget.time.time',return_value=1000+i*61):
                self.assertTrue(reserve(self.db,str(i),daily_limit=500))
        with patch('shared_budget.time.time',return_value=1000+450*61):
            self.assertFalse(reserve(self.db,'451',daily_limit=500))
    def test_mixed_seeded(self):
        with closing(sqlite3.connect(self.db)) as c, c:
            c.execute('CREATE TABLE budget(day TEXT PRIMARY KEY,used INTEGER NOT NULL)')
            c.execute("INSERT INTO budget VALUES(date('now'),449)")
        self.assertTrue(reserve(self.db,'a',daily_limit=450))
        self.assertFalse(reserve(self.db,'b',daily_limit=450))
    def test_concurrent(self):
        with ThreadPoolExecutor(max_workers=12) as pool:
            results=list(pool.map(lambda i:reserve(self.db,str(i),daily_limit=7),range(30)))
        self.assertEqual(sum(results),7)
    def test_duplicate(self):
        self.assertTrue(reserve(self.db,'a',daily_limit=450))
        self.assertFalse(reserve(self.db,'a',daily_limit=450))
    def test_rate(self):
        self.assertEqual(sum(reserve(self.db,str(i),daily_limit=450) for i in range(20)),15)
if __name__=='__main__': unittest.main()
