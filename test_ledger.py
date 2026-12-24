import unittest,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ledger import Ledger
class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'ledger.db'
        self.l=Ledger(self.path)
        self.t={'task_id':'T','nonce':'N','revision':1,'allowed_keys':['a']}
    def test_race(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            tokens=list(pool.map(lambda _:self.l.reserve(self.t),range(16)))
        self.assertEqual(sum(x is not None for x in tokens),1)
    def test_restart(self):
        token=self.l.reserve(self.t)
        self.assertTrue(self.l.transition(self.t,token,'RESERVED',{'step':1}))
        other=Ledger(self.path)
        self.assertEqual(other.read(self.t),('RESERVED',{'step':1}))
        self.assertIsNone(other.reserve(self.t))
    def test_recovery(self):
        token=self.l.reserve(self.t)
        self.assertTrue(Ledger(self.path).transition(self.t,token,'INTERRUPTED',{'reason':'operator confirmed stopped'}))
        self.assertIsNone(self.l.reserve(self.t))
        self.assertFalse(self.l.transition(self.t,token,'COMPLETE',{}))
    def test_token(self):
        self.l.reserve(self.t)
        self.assertFalse(self.l.transition(self.t,'wrong','COMPLETE',{}))
    def test_conflict(self):
        self.l.reserve(self.t)
        with self.assertRaises(ValueError): self.l.reserve(dict(self.t,revision=2))
    def test_terminal(self):
        token=self.l.reserve(self.t)
        self.assertTrue(self.l.transition(self.t,token,'COMPLETE',{'ok':True}))
        self.assertFalse(self.l.transition(self.t,token,'FAILED',{}))
    def test_limit(self):
        token=self.l.reserve(self.t)
        with self.assertRaises(ValueError): self.l.transition(self.t,token,'RESERVED','x'*33000)
