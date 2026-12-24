import unittest,tempfile
from pathlib import Path
from dispatch_checkpoint import deliver
from dispatch_cli import fixture
class Store:
    def __init__(self): self.lines={}
    def ensure_line(self,kind,marker,line):
        k=(kind,marker)
        if k in self.lines and self.lines[k]!=line: raise ValueError('conflict')
        self.lines[k]=line
class CheckpointTests(unittest.TestCase):
    def test_replay(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(); t=fixture('python')[0]; db=Path(d)/'db'
            self.assertEqual(deliver(s,db,t,lambda _: {'status':'PASS'}),deliver(s,db,t,lambda _:self.fail()))
            self.assertEqual(len(s.lines),2)
    def test_interrupted(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(); t=fixture('node')[0]; db=Path(d)/'db'
            def fail(_): raise RuntimeError('interrupted')
            with self.assertRaises(RuntimeError): deliver(s,db,t,fail)
            with self.assertRaises(ValueError): deliver(s,db,t,lambda _:self.fail())
    def test_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(); t=fixture('playwright')[0]; db=Path(d)/'db'
            deliver(s,db,t,lambda _: {'status':'PASS'})
            t['revision']=2
            with self.assertRaises(ValueError): deliver(s,db,t,lambda _:self.fail())
