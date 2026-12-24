import unittest,tempfile,multiprocessing,sqlite3
from pathlib import Path
from contextlib import closing
from ledger import Ledger
from shared_budget import reserve

def task(i):
    return dict(task_id=str(i),nonce='N',revision=1,allowed_keys=['x'])

def child(db):
    l=Ledger(db)
    t=task(1)
    token=l.reserve_budget(t,limit=450,ai=True)
    assert token
    assert l.transition(t,token,'RESERVED',{'step':1})

class OwnershipTests(unittest.TestCase):
    def test_dead_owner(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'db'
            l=Ledger(db)
            p=multiprocessing.get_context('spawn').Process(target=child,args=(db,))
            p.start(); p.join(15)
            if p.is_alive():
                p.terminate(); p.join(); self.fail('child timeout')
            self.assertEqual(p.exitcode,0)
            self.assertTrue(l.reserve_budget(task(2),limit=450,ai=True))
            self.assertEqual(l.recover_abandoned(),1)
            self.assertEqual(l.read(task(1)),('INTERRUPTED',{'step':1}))
            self.assertEqual(l.read(task(2)),('RESERVED',None))
            self.assertIsNone(l.reserve_budget(task(1),limit=450,ai=True))
            self.assertEqual(l.recover_abandoned(),0)
            with closing(sqlite3.connect(db)) as c:
                self.assertEqual(c.execute('SELECT SUM(used) FROM budget').fetchone()[0],2)
    def test_untracked_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/'db')
            l.reserve(task(3))
            with closing(l.connect()) as c:
                c.execute('DELETE FROM task_owners')
            self.assertEqual(l.recover_abandoned(),0)
            self.assertEqual(l.read(task(3)),('RESERVED',None))
