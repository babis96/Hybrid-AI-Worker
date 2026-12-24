import unittest,tempfile,json
from pathlib import Path
from backlog import Backlog
from private_backlog import ingest_batch
class Store:
    def __init__(self,batch): self.raw=json.dumps(batch); self.fail=True
    def pending(self): return self.raw
    def clear_if_equal(self,raw):
        if self.fail: raise OSError('clear')
        if raw!=self.raw: raise ValueError('conflict')
        self.raw=None
class PrivateBatchTests(unittest.TestCase):
    def test_replay(self):
        with tempfile.TemporaryDirectory() as d:
            b=Backlog(Path(d)/'db')
            batch={'tasks':[{'id':i,'suite':'private-node','input':{},'priority':0,'deps':deps} for i,deps in [('a',[]),('b',['a']),('c',['b'])]]}
            s=Store(batch)
            with self.assertRaises(OSError): ingest_batch(b,s,batch)
            s.fail=False; ingest_batch(b,s,batch)
            for i in ('a','b','c'):
                id,_,token=b.claim(); self.assertEqual(id,i)
                self.assertTrue(b.finish(id,token,{'status':'PASS'}))
            self.assertIsNone(b.claim())
    def test_unapproved(self):
        with tempfile.TemporaryDirectory() as d:
            b=Backlog(Path(d)/'db')
            with self.assertRaises(ValueError): ingest_batch(b,Store({'tasks':[]}),{'tasks':[1]})
            self.assertIsNone(b.claim())
