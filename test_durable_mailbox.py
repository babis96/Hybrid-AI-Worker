from contextlib import closing
import unittest,tempfile,json
from pathlib import Path
from ledger import Ledger
from durable_mailbox import deliver
class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger=Ledger(Path(self.tmp.name)/'ledger.db')
        self.e={'scope':'synthetic','task':{'task_id':'HW-TEST-012','nonce':'TEST-012','revision':1,'allowed_keys':['value']},'document':{},'patch':[{'op':'add','key':'value','value':42}]}
        self.out=[]
    def run_task(self,publish=None):
        return deliver(json.dumps(self.e),self.ledger,publish or self.out.append)
    def test_replay(self):
        a=self.run_task(); b=self.run_task()
        self.assertEqual(a,b); self.assertEqual(self.out[0],self.out[1])
        self.assertEqual(a['outcome']['document']['value'],42)
        with closing(self.ledger.connect()) as c:
            self.assertEqual(c.execute('SELECT used FROM synthetic_budget').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COALESCE(SUM(used),0) FROM budget').fetchone()[0],0)
    def test_delivery_failure(self):
        def fail(_): raise OSError('network')
        with self.assertRaises(OSError): self.run_task(fail)
        self.ledger=Ledger(self.ledger.path)
        self.assertEqual(self.run_task()['outcome']['document']['value'],42)
    def test_payload_conflict(self):
        self.run_task(); self.e['patch'][0]['value']=43
        with self.assertRaises(ValueError): self.run_task()
    def test_scope(self):
        self.e['scope']='private'
        with self.assertRaises(ValueError): self.run_task()
    def test_legacy_identity(self):
        self.ledger.reserve(self.e['task'])
        with self.assertRaises(ValueError): self.run_task()
    def test_dynamic_identity(self):
        self.run_task(); self.e['task']['nonce']='TEST-013'
        self.assertEqual(self.run_task()['nonce'],'TEST-013')
    def test_interrupted(self):
        self.run_task()
        with closing(self.ledger.connect()) as c: c.execute("UPDATE tasks SET state='RESERVED'")
        with self.assertRaises(RuntimeError): self.run_task()
