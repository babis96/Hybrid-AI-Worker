import unittest,json,tempfile
from pathlib import Path
from ledger import Ledger
from bridge import ingest
class BridgeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.l=Ledger(Path(tmp.name)/'db')
        self.e={'scope':'synthetic','task':{'task_id':'T','nonce':'N','revision':1,'allowed_keys':['a']},'document':{},'patch':[{'op':'add','key':'a','value':1}]}
    def send(self): return json.loads(ingest(json.dumps(self.e),ledger=self.l))
    def test_e2e(self):
        r=self.send()
        self.assertEqual(r['outcome']['document'],{'a':1})
        self.assertEqual(r['nonce'],'N')
        self.assertEqual(self.l.read(self.e['task'])[0],'COMPLETE')
    def test_duplicate(self):
        self.send()
        self.assertEqual(self.send()['outcome']['status'],'BLOCKED')
    def test_private(self):
        self.e['scope']='private'
        with self.assertRaises(ValueError): self.send()
    def test_duplicate_json(self):
        with self.assertRaises(ValueError): ingest('{"scope":"synthetic","scope":"private"}',ledger=self.l)
    def test_legacy_budget(self):
        for i in range(10): self.assertIsNotNone(self.l.reserve(dict(self.e['task'],nonce=str(i))))
        self.assertEqual(self.send()['outcome']['status'],'BLOCKED')
    def test_reject(self):
        self.e['patch'][0]['key']='blocked'
        self.assertEqual(self.send()['outcome']['status'],'REJECTED')
