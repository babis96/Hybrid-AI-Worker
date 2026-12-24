import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from parallel_backlog import ParallelBacklog
from local_audit_lane import admit,approved,run
from qa_master_bootstrap import plan,approve
from qa_eligibility import digest
class AuditLaneTests(unittest.TestCase):
    def test_admission(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); a=root/'audit-approvals'; a.mkdir(mode=0o700)
            p=plan({'QBE-001':{'id':'QBE-001','dependencies':[],'status':'UNVERIFIED'}})
            approve(a,p,'APPROVE '+digest(p))
            q=ParallelBacklog(root/'queue.db')
            admit(root,q); admit(root,q)
            id,row,token=q.claim_lane('local-audit')
            self.assertEqual(id,'QBE-001-A')
            with self.assertRaises(ValueError): approved(root,id,{**row,'approval_sha256':'wrong'})
            with patch('local_audit_lane.execute',return_value={'status':'PASS','parent_certified':False}) as e:
                self.assertEqual(run(root,id,row)['status'],'PASS')
                e.assert_called_once()
            self.assertTrue(q.finish(id,token,{'status':'PASS'}))
            admit(root,q)
            self.assertIsNone(q.claim_lane('local-audit'))
