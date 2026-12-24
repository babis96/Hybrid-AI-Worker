import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from qa_inventory import PATHS,PIN,verify
from qa_eligibility import digest,write_private_new
from qa_master_bootstrap import plan,approve
from qa_live_review import REPO
from parallel_backlog import ParallelBacklog
from qa_audit_progress import import_inventory,comparison_plan,run_comparison
class ProgressTests(unittest.TestCase):
    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); a=root/'audit-approvals'; a.mkdir(mode=0o700)
            p=plan({'QBE-001':{'id':'QBE-001','dependencies':[],'status':'UNVERIFIED'}})
            approve(a,p,'APPROVE '+digest(p))
            report={'pin':PIN,'files':{x:{'sha':'a'*40,'interfaces':['x']} for x in PATHS},'branches':{'test':'b'*40}}
            write_private_new(a/'inventory.json',report)
            write_private_new(a/'certificate.json',verify(report,report))
            q=ParallelBacklog(root/'queue.db')
            row={'lane':'local-audit','repository':REPO,'files':list(PATHS),'approval_sha256':digest(p)}
            with self.assertRaises(ValueError): import_inventory(root,q,row)
            with patch('qa_audit_progress.KNOWN',digest(report)):
                import_inventory(root,q,row); import_inventory(root,q,row)
            self.assertEqual(len(q.completed()),1)
            self.assertIsNone(q.claim_lane('local-audit'))
    def test_comparison_requires_approval(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(OSError): run_comparison(Path(d))
            self.assertIs(comparison_plan()['disclosure'],False)
