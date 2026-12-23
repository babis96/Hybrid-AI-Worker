import tempfile,unittest
from pathlib import Path
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
class RecoveryTests(unittest.TestCase):
    def test_completed_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); q=ParallelBacklog(p/'db')
            payload={'lane':'free-api','repository':'fixture','files':['a']}
            q.add_task('a',payload)
            id,row,token=q.claim_lane('free-api')
            def recover(i,r,t):
                self.assertEqual((i,r,t),(id,row,token))
                return {'status':'PASS'}
            o=Orchestrator(q,{},p/'lock',recover_result=recover)
            o.recover()
            self.assertEqual(q.completed(),[('a',{'status':'PASS'})])
            self.assertIsNone(q.claim_lane('free-api'))
    def test_invalid_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); q=ParallelBacklog(p/'db')
            q.add_task('a',{'lane':'free-api','repository':'fixture','files':['a']})
            q.claim_lane('free-api')
            def recover(*args): raise ValueError('bad receipt')
            Orchestrator(q,{},p/'lock',recover_result=recover).recover()
            self.assertEqual(q.completed(),[])
            self.assertIsNone(q.claim_lane('free-api'))
