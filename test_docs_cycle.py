from contextlib import closing
import unittest,tempfile,json
from pathlib import Path
from ledger import Ledger
from docs_cycle import document_cycle
class Store:
    def __init__(self,raw): self.raw=raw; self.lines={}; self.fail=False
    def pending(self): return self.raw
    def ensure_line(self,channel,marker,line):
        if self.fail and channel=='log': raise OSError('log unavailable')
        key=(channel,marker)
        if key in self.lines and self.lines[key]!=line: raise ValueError('conflict')
        self.lines[key]=line
    def clear_if_equal(self,raw):
        if self.raw!=raw: raise ValueError('pending changed')
        self.raw=None
class DocsTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.ledger=Ledger(Path(d.name)/'ledger.db')
        self.raw=json.dumps({'scope':'synthetic','task':{'task_id':'HW-TEST-DOCS','nonce':'DOCS-013','revision':1,'allowed_keys':['value']},'document':{},'patch':[{'op':'add','key':'value','value':13}]})
        self.store=Store(self.raw)
    def test_roundtrip(self):
        r=document_cycle(self.store,self.ledger,lambda _:None)
        self.assertEqual(r['outcome']['document']['value'],13)
        self.assertEqual(len(self.store.lines),2)
        self.assertIsNone(self.store.raw)
    def test_partial_write(self):
        self.store.fail=True
        with self.assertRaises(OSError): document_cycle(self.store,self.ledger,lambda _:None)
        self.assertEqual(self.store.raw,self.raw)
        self.assertEqual(len(self.store.lines),1)
        self.store.fail=False
        document_cycle(self.store,self.ledger,lambda _:None)
        self.assertEqual(len(self.store.lines),2)
        with closing(self.ledger.connect()) as c:
            self.assertEqual(c.execute('SELECT used FROM synthetic_budget').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COALESCE(SUM(used),0) FROM budget').fetchone()[0],0)
    def test_idle(self):
        self.store.raw=None
        self.assertEqual(document_cycle(self.store,self.ledger,lambda _:self.fail()),{'status':'IDLE'})
