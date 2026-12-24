import contextlib
import multiprocessing as mp
import sqlite3
import tempfile
import unittest
from ledger import Ledger
from shared_budget import reserve

def task(i):
    return dict(task_id='t'+str(i),nonce='n'+str(i),revision=1,allowed_keys=['x'])

def attempt(args):
    p,i=args
    if i%2:
        return bool(Ledger(p).reserve_budget(task(i),ai=True,token_bound=100))
    return reserve(p,'provider:'+str(i),token_bound=100)

class MixedQuota(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=self.tmp.name+'/ledger.db'
        self.ledger=Ledger(self.p)
    def test_daily_and_concurrency(self):
        with mp.get_context('spawn').Pool(8) as pool:
            for batch in range(30):
                self.assertEqual(sum(pool.map(attempt,[(self.p,batch*20+i) for i in range(20)])),15)
                with contextlib.closing(sqlite3.connect(self.p)) as c:
                    c.execute('UPDATE api_rate SET ts=0')
                    c.commit()
            self.assertFalse(any(pool.map(attempt,[(self.p,1000+i) for i in range(20)])))
        with contextlib.closing(sqlite3.connect(self.p)) as c:
            self.assertEqual(c.execute('SELECT COALESCE(SUM(used),0) FROM budget').fetchone()[0]+c.execute('SELECT COUNT(*) FROM ai22').fetchone()[0],450)
            c.execute("UPDATE budget SET day=date('now','-1 day')")
            c.execute("UPDATE ai22 SET day=date('now','-1 day')")
            c.commit()
        self.assertTrue(attempt((self.p,2000)))
        self.assertTrue(attempt((self.p,2001)))
    def test_tokens_and_rollback(self):
        self.assertTrue(reserve(self.p,'a',token_bound=200000))
        self.assertIsNone(self.ledger.reserve_budget(task(1),ai=True,token_bound=50001))
        self.assertIsNone(self.ledger.read(task(1)))
        self.assertTrue(self.ledger.reserve_budget(task(1),ai=True,token_bound=50000))
        self.assertFalse(reserve(self.p,'b',token_bound=1))
        with contextlib.closing(sqlite3.connect(self.p)) as c:
            self.assertEqual(c.execute('SELECT COUNT(*),SUM(tokens) FROM api_rate').fetchone(),(2,250000))
            self.assertEqual(c.execute('SELECT SUM(used) FROM budget').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM ai22').fetchone()[0],1)
            c.execute('UPDATE api_rate SET ts=0')
            c.commit()
        self.assertTrue(reserve(self.p,'b',token_bound=1))
        self.assertFalse(reserve(self.p,'a',token_bound=1))
if __name__=='__main__':
    unittest.main()