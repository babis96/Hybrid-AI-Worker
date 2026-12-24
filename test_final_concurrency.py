import tempfile,threading,time,unittest
from pathlib import Path
from contextlib import closing
from qa_eligibility import digest,write_private_new
from safe_reuse import provision
from permission_reuse import PATH
from reuse_transaction import locked,revoke
from local_reuse_lane import authorize_local
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator

class FinalTests(unittest.TestCase):
    def test_revocation_serializes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); id='R1'; d=root/'reuse-approvals'/id
            d.parent.mkdir(mode=0o700); d.mkdir(mode=0o700)
            report={'decision':'REUSE'}; h=digest(report)
            write_private_new(d/'report.json',report)
            write_private_new(d/'approval.json',provision(report,'APPROVE '+h))
            row={'lane':'local-reuse','reuse':True,'repository':'babis96/QA-Workstation-','files':[PATH],'task':{'task_id':id},'evidence_sha256':h}
            entered=threading.Event(); done=threading.Event(); errors=[]
            def worker():
                entered.set()
                try: revoke(root,id,row)
                except Exception as e: errors.append(e)
                finally: done.set()
            with locked(root,id,row):
                t=threading.Thread(target=worker); t.start()
                self.assertTrue(entered.wait(2))
                self.assertFalse(done.wait(.1))
                authorize_local(root,id,row)
            t.join(3)
            self.assertTrue(done.is_set()); self.assertFalse(errors)
            with self.assertRaises(ValueError): authorize_local(root,id,row)
    def test_continuous_admission(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); q=ParallelBacklog(root/'queue.db')
            stop=threading.Event(); calls=[]
            def handler(i,r):
                calls.append(i); return {'status':'PASS'}
            def admit():
                i=str(len(calls))
                q.add_task(i,{'lane':'local-reuse','repository':'fixture','files':['x']})
                if len(calls)>=3: stop.set()
            timer=threading.Timer(12,stop.set); timer.start()
            try: Orchestrator(q,{'local-reuse':handler},root/'lock').serve(stop,interval=1,admit=admit)
            finally: timer.cancel()
            self.assertGreaterEqual(len(calls),3)
            self.assertEqual(len(calls),len(set(calls)))
            self.assertEqual(len(q.completed()),len(calls))
