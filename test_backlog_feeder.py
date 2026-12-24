import tempfile,unittest
from pathlib import Path
from backlog_feeder import feed_approved
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator

def row(id,priority=0,deps=(),approved=True):
    return dict(task={'task_id':id},lane='free-api',repository='fixture',files=[id],priority=priority,dependencies=list(deps),approved=approved)

def authorize(id,r):
    if not r['approved']: raise ValueError('denied')

class FeederTests(unittest.TestCase):
    def test_execution_order_and_replay(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); q=ParallelBacklog(p/'db')
            rows=[row('child',100,['parent']),row('parent',10),row('other'),row('denied',99,approved=False)]
            calls=[]
            def run(id,payload):
                calls.append(id)
                return {'status':'PASS'}
            feed_approved(q,rows,authorize,lambda *_:True)
            o=Orchestrator(q,{'free-api':run},p/'lock')
            for _ in range(3): self.assertTrue(o.tick('free-api'))
            self.assertEqual(calls,['parent','child','other'])
            feed_approved(q,rows,authorize,lambda *_:True)
            self.assertFalse(o.tick('free-api'))
    def test_failure_blocks_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); q=ParallelBacklog(p/'db')
            feed_approved(q,[row('child',100,['parent']),row('parent'),row('missing',99,['absent'])],authorize,lambda *_:True)
            o=Orchestrator(q,{'free-api':lambda *_:{'status':'FAIL','failure_class':'infrastructure_or_unknown'}},p/'lock')
            self.assertTrue(o.tick('free-api'))
            self.assertFalse(o.tick('free-api'))
            self.assertEqual(q.completed(),[('parent',{'status':'FAIL','failure_class':'infrastructure_or_unknown'})])
