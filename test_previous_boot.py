import tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from ledger import Ledger

class PreviousBootTests(unittest.TestCase):
    def scenario(self,old_host,new_host,old_boot='old',old_ns=12,expected=0):
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(Path(d)/'db')
            t=dict(task_id='T',nonce='N',revision=1,allowed_keys=['x'])
            with patch('ledger.installation_identity',return_value=old_host), patch('ledger.owner_identity',return_value=(old_boot,old_ns,123,'1')):
                token=l.reserve_budget(t,limit=450,ai=True)
            self.assertTrue(token)
            self.assertTrue(l.transition(t,token,'RESERVED',{'step':1}))
            with patch('ledger.installation_identity',return_value=new_host), patch('ledger.owner_identity',return_value=('new',12,456,'2')):
                self.assertEqual(l.recover_abandoned(),expected)
                self.assertEqual(l.recover_abandoned(),0)
            self.assertEqual(l.read(t),('INTERRUPTED' if expected else 'RESERVED',{'step':1}))
            with closing(l.connect()) as c:
                self.assertEqual(c.execute('SELECT SUM(used) FROM budget').fetchone()[0],1)
            self.assertIsNone(l.reserve_budget(t,limit=450,ai=True))
    def test_same_installation(self): self.scenario('A','A',expected=1)
    def test_foreign_installation(self): self.scenario('A','B')
    def test_unknown_installation(self): self.scenario(None,'A')
    def test_missing_current_identity(self): self.scenario('A',None)
    def test_foreign_namespace(self): self.scenario('A','A',old_boot='new',old_ns=99)
