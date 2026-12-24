import unittest,tempfile,concurrent.futures
from pathlib import Path
from parallel_backlog import ParallelBacklog
class ParallelTests(unittest.TestCase):
    def test_parallel_claims(self):
        with tempfile.TemporaryDirectory() as d:
            b=ParallelBacklog(Path(d)/'queue.db')
            for id,lane,path in [('a','scheduled','a.py'),('b','free-api','b.py'),('c','free-api','a.py')]:
                b.add_task(id,dict(lane=lane,repository='synthetic',files=[path]))
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                results=list(pool.map(b.claim_lane,['scheduled','free-api']))
            self.assertEqual({r[0] for r in results},{'a','b'})
            self.assertTrue(b.finish('b',results[1][2],{'status':'PASS'}))
            self.assertIsNone(b.claim_lane('free-api'))
            self.assertTrue(b.finish('a',results[0][2],{'status':'PASS'}))
            self.assertEqual(b.claim_lane('free-api')[0],'c')
    def test_quarantine_blocks(self):
        with tempfile.TemporaryDirectory() as d:
            b=ParallelBacklog(Path(d)/'queue.db')
            for id,lane in [('a','scheduled'),('b','free-api')]:
                b.add_task(id,dict(lane=lane,repository='synthetic',files=['a.py']))
            b.claim_lane('scheduled');b.quarantine('a')
            self.assertIsNone(b.claim_lane('free-api'))
