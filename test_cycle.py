from contextlib import closing
import unittest,tempfile,json
from pathlib import Path
from ledger import Ledger
from cycle import cycle
class CycleTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.ledger=Ledger(Path(t.name)/'ledger.db')
        self.raw=json.dumps({'scope':'synthetic','task':{'task_id':'HW-TEST-013','nonce':'TEST-013','revision':1,'allowed_keys':['value']},'document':{},'patch':[{'op':'add','key':'value','value':13}]})
        self.sent=[]; self.received=[]
    def test_roundtrip(self):
        r=cycle(self.raw,self.ledger,self.sent.append,self.received.append)
        self.assertEqual(self.sent,[self.raw])
        self.assertEqual(json.loads(self.received[0]),r)
        self.assertEqual(r['outcome']['document']['value'],13)
    def test_send_failure(self):
        def fail(s): raise OSError('send')
        with self.assertRaises(OSError): cycle(self.raw,self.ledger,fail,self.received.append)
        self.assertIsNone(self.ledger.read(json.loads(self.raw)['task']))
        self.assertEqual(cycle(self.raw,self.ledger,self.sent.append,self.received.append)['outcome']['document']['value'],13)
    def test_receive_failure(self):
        def fail(s): raise OSError('receive')
        with self.assertRaises(OSError): cycle(self.raw,self.ledger,self.sent.append,fail)
        r=cycle(self.raw,Ledger(self.ledger.path),self.sent.append,self.received.append)
        self.assertEqual(r['outcome']['document']['value'],13)
        with closing(self.ledger.connect()) as c:
            self.assertEqual(c.execute('SELECT used FROM synthetic_budget').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT COALESCE(SUM(used),0) FROM budget').fetchone()[0],0)
