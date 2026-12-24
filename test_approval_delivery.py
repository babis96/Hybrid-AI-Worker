import unittest,tempfile,json
from pathlib import Path
from unittest.mock import Mock
from approval_delivery import deliver
from approved_worktree import PATCH
class ApprovalDeliveryTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.db=Path(d.name)/'db'
        self.e={'scope':'approved-worktree','task_id':'T','nonce':'N','revision':1,'repository':'example/repo','approval':{'branch':'feature','commit':'a'*40,'blob_sha':'b'*40,'patch':PATCH,'approved':True}}
        self.s=Mock(); self.s.pending.return_value=json.dumps(self.e)
        self.run=Mock(return_value={'status':'VALIDATED'})
        self.allowed={('example/repo','feature')}
    def call(self): return deliver(self.s,self.db,self.run,self.allowed)
    def test_replay(self):
        self.assertEqual(self.call()['revision'],1); self.call(); self.run.assert_called_once()
    def test_partial_delivery(self):
        self.s.ensure_line.side_effect=RuntimeError('offline')
        with self.assertRaises(RuntimeError): self.call()
        self.s.ensure_line.side_effect=None; self.call(); self.run.assert_called_once()
    def test_conflict(self):
        self.call(); self.e['revision']=2; self.s.pending.return_value=json.dumps(self.e)
        with self.assertRaises(ValueError): self.call()
    def test_failed(self):
        self.run.side_effect=RuntimeError('failure')
        with self.assertRaises(RuntimeError): self.call()
        with self.assertRaises(ValueError): self.call()
        self.run.assert_called_once()
    def test_unapproved(self):
        self.e['approval']['approved']=False; self.s.pending.return_value=json.dumps(self.e)
        with self.assertRaises(ValueError): self.call()
        self.run.assert_not_called()
