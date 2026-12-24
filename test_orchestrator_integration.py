import tempfile,threading,unittest
from pathlib import Path
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
class IntegrationTests(unittest.TestCase):
    def test_dynamic_admission(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); q=ParallelBacklog(p/'db')
            stop=threading.Event(); done=threading.Event()
            def admit():
                q.add_task('new',{'lane':'free-api','repository':'fixture','files':['a']})
            def handle(id,row):
                done.set()
                return {'status':'PASS'}
            o=Orchestrator(q,{'free-api':handle},p/'lock')
            t=threading.Thread(target=o.serve,args=(stop,1,admit))
            t.start()
            try: self.assertTrue(done.wait(8))
            finally: stop.set(); t.join(8)
            self.assertFalse(t.is_alive())
            self.assertEqual(q.completed(),[('new',{'status':'PASS'})])
