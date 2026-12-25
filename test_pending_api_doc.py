import unittest,tempfile,json
from pathlib import Path
from parallel_backlog import ParallelBacklog
from pending_api_doc import cycle,PENDING,row_from_text
from restricted_first_task import plan
class Store:
    ids={'pending':PENDING}
    def __init__(self,raw): self.raw=raw; self.log=[]
    def pending(self): return self.raw
    def ensure_line(self,*args): self.log.append(args)
    def clear_if_equal(self,raw):
        assert self.raw==raw
        self.raw=None
class PendingTests(unittest.TestCase):
    def test_cycle(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'q.db')
            task=plan()['task']; task.update(task_id='DOC-001',nonce='DOC-001-V1')
            store=Store(json.dumps(task))
            cycle(Path(d),q,lambda *_:True,store)
            cycle(Path(d),q,lambda *_:True,store)
            id,row,token=q.claim_lane('free-api')
            self.assertEqual(id,'DOC-001')
            self.assertTrue(q.finish(id,token,{'status':'PASS'}))
            cycle(Path(d),q,lambda *_:True,store)
            self.assertIsNone(store.raw)
            self.assertEqual(len(store.log),1)
            self.assertIsNone(q.claim_lane('free-api'))
    def test_reconcile(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'q.db')
            task=plan()['task']; task.update(task_id='OLD',nonce='OLD-V1')
            q.add_task('OLD',row_from_text(json.dumps(task)))
            q.claim_lane('free-api'); q.quarantine('OLD')
            task.update(task_id='NEW',nonce='NEW-V1')
            q.add_task('NEW',row_from_text(json.dumps(task)))
            self.assertIsNone(q.claim_lane('free-api'))
            q.reconcile_restricted('OLD')
            self.assertEqual(q.claim_lane('free-api')[0],'NEW')
            with self.assertRaises(ValueError): q.reconcile_restricted('OLD')

    def test_batch(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'q.db')
            tasks=[dict(plan()['task'],task_id=f'BATCH-{i:03}',nonce=f'BATCH-{i:03}-V1') for i in range(35)]
            store=Store(json.dumps(tasks))
            cycle(Path(d),q,lambda *_:True,store)
            cycle(Path(d),q,lambda *_:True,store)
            for task in tasks:
                id,row,token=q.claim_lane('free-api')
                self.assertEqual(id,task['task_id'])
                self.assertTrue(q.finish(id,token,{'status':'PASS'}))
            cycle(Path(d),q,lambda *_:True,store)
            self.assertIsNone(store.raw)
            self.assertEqual(len(store.log),35)
            self.assertIsNone(q.claim_lane('free-api'))

    def test_batch_duplicate_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'q.db')
            task=plan()['task']
            store=Store(json.dumps([task,task]))
            with self.assertRaises(ValueError):
                cycle(Path(d),q,lambda *_:True,store)
            self.assertIsNotNone(store.raw)
            self.assertIsNone(q.claim_lane('free-api'))

    def test_publish_queue_state(self):
        from pending_api_doc import publish_states
        with tempfile.TemporaryDirectory() as d:
            q=ParallelBacklog(Path(d)/'q.db')
            task=dict(plan()['task'],task_id='STATE-001',nonce='STATE-001-V1')
            q.add_task('STATE-001',row_from_text(json.dumps(task)))
            store=Store(None)
            publish_states(q,store)
            self.assertIn('::PENDING',store.log[0][1])
            id,row,token=q.claim_lane('free-api')
            q.finish(id,token,{'status':'PASS'})
            publish_states(q,store)
            self.assertIn('::PASS',store.log[-1][1])
            self.assertIn('result_sha256',store.log[-1][2])
