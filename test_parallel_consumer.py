import unittest,tempfile
from pathlib import Path
from parallel_backlog import ParallelBacklog
from parallel_consumer import run_scheduled
class ScheduledTests(unittest.TestCase):
    def test_parallel(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'q.db')
            q.add_task('s',{'lane':'scheduled','repository':'synthetic','files':['a.js']})
            q.add_task('a',{'lane':'free-api','repository':'synthetic','files':['b.js']})
            def consume(p):
                claim=q.claim_lane('free-api')
                self.assertEqual(claim[0],'a')
                self.assertTrue(q.finish(claim[0],claim[2],{'status':'PASS'}))
                return {'status':'PASS'}
            self.assertEqual(run_scheduled(q,consume),{'status':'PASS'})
            self.assertEqual(len(q.completed()),2)
    def test_error(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'q.db')
            q.add_task('s',{'lane':'scheduled','repository':'synthetic','files':['a.js']})
            def consume(p): raise ValueError('bad proposal')
            with self.assertRaises(ValueError): run_scheduled(q,consume)
            self.assertIsNone(q.claim_lane('scheduled'))
