import unittest,tempfile,json
from pathlib import Path
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
from local_reuse_lane import execute_local
from safe_reuse import provision
from qa_eligibility import digest
from permission_reuse import PATH
from shared_budget import reserve
class LocalLaneTests(unittest.TestCase):
    def test_local(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); d=p/'reuse-approvals'/'R1'; d.mkdir(parents=True,mode=0o700)
            report={'decision':'REUSE'}
            h=digest(report)
            for name,obj in [('report',report),('approval',provision(report,'APPROVE '+h))]:
                f=d/(name+'.json'); f.write_text(json.dumps(obj)); f.chmod(0o600)
            row={'lane':'local-reuse','reuse':True,'repository':'babis96/QA-Workstation-','files':[PATH],'task':{'task_id':'R1'},'evidence_sha256':h}
            with self.assertRaises(ValueError): execute_local(p,'R1',row)
            db=p/'quota.db'
            self.assertTrue(reserve(db,'first',daily_limit=1))
            self.assertFalse(reserve(db,'second',daily_limit=1))
            q=ParallelBacklog(p/'queue.db'); q.add_task('R1',row)
            calls=[]
            def backend(*args):
                calls.append(1)
                return {'status':'PASS','evidence_sha256':h,'gemini_calls':0,'delivery':False}
            o=Orchestrator(q,{'local-reuse':lambda i,r:execute_local(p,i,r,backend)},p/'lock')
            self.assertTrue(o.tick('local-reuse'))
            q.add_task('R1',row)
            self.assertFalse(o.tick('local-reuse'))
            self.assertEqual(calls,[1])
            (d/'revoked').touch()
            with self.assertRaises(ValueError): execute_local(p,'R1',row,backend)
            self.assertEqual(calls,[1])
