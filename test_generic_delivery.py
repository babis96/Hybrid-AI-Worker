import unittest,json,tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
from generic_cli import fixture
from generic_delivery import deliver
class Store:
    def __init__(self,raw): self.raw=raw; self.lines={}; self.fail=False
    def pending(self): return self.raw
    def ensure_line(self,c,m,l):
        if self.fail and c=='log': raise RuntimeError('delivery interrupted')
        if (c,m) in self.lines and self.lines[c,m]!=l: raise ValueError('conflict')
        self.lines[c,m]=l
    def clear_if_equal(self,raw):
        if self.raw!=raw: raise ValueError('changed')
        self.raw=None
class DeliveryTests(unittest.TestCase):
    def test_recovery(self):
        inv,policy,e=fixture(); raw=json.dumps(e); s=Store(raw); s.fail=True
        with tempfile.TemporaryDirectory() as d,patch('generic_delivery.execute',return_value={'status':'PASS'}) as run:
            db=Path(d)/'db'; digest=hashlib.sha256(raw.encode()).hexdigest()
            with self.assertRaises(RuntimeError): deliver(s,db,inv,policy,approved_digest=digest)
            s.fail=False
            self.assertEqual(deliver(s,db,inv,policy,approved_digest=digest)['status'],'PASS')
            self.assertEqual(run.call_count,1); self.assertEqual(len(s.lines),2); self.assertIsNone(s.raw)
    def test_digest(self):
        inv,policy,e=fixture()
        with tempfile.TemporaryDirectory() as d,patch('generic_delivery.execute') as run:
            with self.assertRaises(ValueError): deliver(Store(json.dumps(e)),Path(d)/'db',inv,policy,approved_digest='bad')
            run.assert_not_called()
