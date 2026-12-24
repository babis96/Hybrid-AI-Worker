import unittest,tempfile
from pathlib import Path
from repair_cycle import repair
from generic_cli import fixture
class RepairTests(unittest.TestCase):
    def test_repair_and_replay(self):
        inv,policy,e=fixture(); calls=[]
        def propose(t,f): calls.append(f); return e['patch']
        def run(t,p): return {'status':'PASS' if len(calls)==2 else 'FAIL','executed':2,'exit_code':0 if len(calls)==2 else 1}
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'db'
            r=repair(e['task'],inv,policy,propose,run,db,approved=True)
            self.assertEqual(r['attempt'],2); self.assertEqual(calls[1]['status'],'FAIL')
            self.assertEqual(repair(e['task'],inv,policy,propose,run,db,approved=True),r)
            self.assertEqual(len(calls),2)
    def test_interrupted(self):
        inv,policy,e=fixture()
        def fail(*a): raise RuntimeError('interrupted')
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'db'
            with self.assertRaises(RuntimeError): repair(e['task'],inv,policy,fail,fail,db,approved=True)
            with self.assertRaises(ValueError): repair(e['task'],inv,policy,fail,fail,db,approved=True)
    def test_limit(self):
        inv,policy,e=fixture()
        with tempfile.TemporaryDirectory() as d:
            r=repair(e['task'],inv,policy,lambda *a:e['patch'],lambda *a:{'status':'FAIL','executed':2,'exit_code':1},Path(d)/'db',approved=True,max_attempts=1)
            self.assertEqual(r['attempt'],1); self.assertEqual(r['status'],'FAIL')
