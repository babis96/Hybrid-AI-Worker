import unittest
from runner import execute
from ledger import Ledger
import tempfile
from pathlib import Path

class RunnerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger=Ledger(Path(tmp.name)/'ledger.db')
        self.t={'task_id':'T1','nonce':'N1','revision':1,'allowed_keys':['b']}
        self.p=[{'op':'add','key':'b','value':2}]
    def test_child(self):
        self.assertEqual(execute(self.t,{},self.p,ledger=self.ledger)['document'],{'b':2})
    def test_rejection(self):
        self.p[0]['key']='blocked'
        self.assertEqual(execute(self.t,{},self.p,ledger=self.ledger)['status'],'REJECTED')
    def test_input_limit(self):
        with self.assertRaises(ValueError): execute(self.t,{'a':'x'*17000},self.p,ledger=self.ledger)
    def test_timeout(self):
        self.assertEqual(execute(self.t,{},self.p,ledger=self.ledger,timeout=0.000001)['status'],'TIMEOUT')
    def test_timeout_limit(self):
        with self.assertRaises(ValueError): execute(self.t,{},self.p,ledger=self.ledger,timeout=6)
    def test_original(self):
        d={}
        execute(self.t,d,self.p,ledger=self.ledger)
        self.assertEqual(d,{})
