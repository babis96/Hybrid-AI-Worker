import tempfile,unittest,threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
class SupervisorTests(unittest.TestCase):
    def test_parallel(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'db')
            barrier=threading.Barrier(2)
            def handler(id,p):
                barrier.wait(timeout=5)
                return {'status':'PASS'}
            for lane in ('scheduled','free-api'):
                q.add_task(lane,{'lane':lane,'repository':'fixture','files':[lane]})
            o=Orchestrator(q,{lane:handler for lane in ('scheduled','free-api')},Path(d)/'lock')
            with ThreadPoolExecutor(2) as pool:
                a=pool.submit(o.tick,'scheduled'); b=pool.submit(o.tick,'free-api')
                self.assertTrue(a.result()); self.assertTrue(b.result())
            self.assertEqual(len(q.completed()),2)
    def test_restart(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'db')
            q.add_task('a',{'lane':'free-api','repository':'fixture','files':['a']})
            q.claim_lane('free-api')
            o=Orchestrator(q,{},Path(d)/'lock')
            o.recover()
            self.assertEqual(q.interrupted(),[])
            self.assertIsNone(q.claim_lane('free-api'))
    def test_error(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'db')
            q.add_task('a',{'lane':'free-api','repository':'fixture','files':['a']})
            def fail(*args): raise RuntimeError('fixture')
            o=Orchestrator(q,{'free-api':fail},Path(d)/'lock')
            self.assertFalse(o.tick('free-api'))
            self.assertIsNone(q.claim_lane('free-api'))
