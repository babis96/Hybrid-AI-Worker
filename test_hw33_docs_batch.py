import json,tempfile,unittest
from pathlib import Path
from synthetic_registry import registry
from hw33_docs_batch import deliver
class Store:
    def __init__(self):
        self.raw=json.dumps({'scope':'synthetic-hw33','tasks':[{k:v for k,v in a.items() if k!='threshold'}|{'objective':f"Free shipping starts at exactly {a['threshold']} cents; preserve other behavior."} for a in registry().values()]})
        self.lines={}
    def pending(self): return self.raw
    def read(self,c): return '\n'.join(v for (channel,_),v in self.lines.items() if channel==c),'rev'
    def ensure_line(self,c,m,l):
        if (c,m) in self.lines and self.lines[c,m]!=l: raise ValueError('conflict')
        self.lines[c,m]=l
    def clear_if_equal(self,raw):
        assert self.raw==raw
        self.raw=None
class BatchTests(unittest.TestCase):
    def test_delivery_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); store=Store(); raw=store.raw
            for i,a in enumerate(registry().values()):
                p={k:a[k] for k in ('task_id','nonce','revision','source_sha256')}
                p['replacement']=a['source'].replace(' > ',' >= ')
                (folder/f'hw33-proposal ({i}).txt').write_text('HW33_PROPOSAL:'+json.dumps(p))
            db=folder/'receipts.db'
            self.assertEqual(deliver(store,folder,db,30),{'status':'PASS','completed':3})
            self.assertIsNone(store.raw); self.assertEqual(len(store.lines),6)
            self.assertEqual(deliver(store,folder,db,30),{'status':'PASS','completed':3,'already_delivered':True})
            store.raw=raw
            self.assertEqual(deliver(store,folder,db,30)['completed'],3)
            self.assertEqual(len(store.lines),6)
    def test_invalid_pending(self):
        s=Store();s.raw='{}'
        with self.assertRaisesRegex(ValueError,'pending mismatch'): deliver(s,'.',':memory:',1)
