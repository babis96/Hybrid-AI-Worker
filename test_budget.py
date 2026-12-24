import unittest,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ledger import Ledger
from runner import execute

class BudgetTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'db'
        self.l=Ledger(self.path)
        self.t={'task_id':'T','nonce':'N','revision':1,'allowed_keys':['a']}
        self.p=[{'op':'add','key':'a','value':1}]
    def test_budget_race(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            tokens=list(pool.map(lambda i: Ledger(self.path).reserve_budget(dict(self.t,nonce=str(i)),3),range(16)))
        self.assertEqual(sum(x is not None for x in tokens),3)
    def test_duplicate_race(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda i: execute(self.t,{},self.p,ledger=Ledger(self.path)),range(12)))
        self.assertEqual(sum(x['status']=='PROPOSED' for x in results),1)
        self.assertEqual(sum(x['status']=='BLOCKED' for x in results),11)
    def test_required(self):
        with self.assertRaises(TypeError): execute(self.t,{},self.p)
    def test_invalid_budget(self):
        with self.assertRaises(ValueError): execute(self.t,{},self.p,ledger=self.l,limit=11)
    def test_persistence(self):
        execute(self.t,{},self.p,ledger=self.l,limit=1)
        self.assertEqual(execute(dict(self.t,nonce='new'),{},self.p,ledger=Ledger(self.path),limit=1)['status'],'BLOCKED')
    def test_failure_consumes(self):
        execute(self.t,{},[{'op':'bad'}],ledger=self.l,limit=1)
        self.assertEqual(execute(dict(self.t,nonce='new'),{},self.p,ledger=self.l,limit=1)['status'],'BLOCKED')
