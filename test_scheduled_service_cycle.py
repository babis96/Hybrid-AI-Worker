import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from parallel_backlog import ParallelBacklog
from scheduled_service_cycle import cycle
from test_scheduled_doc import Store
from oauth_transport import private_write

class ScheduledServiceTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); q=ParallelBacklog(p/'queue.db'); s=Store()
            rows=[(id,{'lane':'scheduled','repository':'fixture','files':['x'],'root':d,'commit':'fixture','cp':{'id':id,'path':'x','test':'test','objective':'fix'}}) for id in ('one','two')]
            with patch('scheduled_doc.inventory',return_value={'x':b'old','test':b'tests'}):
                self.assertEqual(cycle(s,p,q,rows),'WAITING')
                a=json.loads((p/'scheduled-doc-arm.json').read_text())
                e={'path':'x','before_sha256':a['digest'],'nonce':a['nonce'],'replacement':'new'}
                private_write(p/'one.scheduled-receipt.txt','CP003_PROPOSAL:'+json.dumps([e]))
                self.assertEqual(cycle(s,p,q,rows),'ADMITTED')
                with q.connect() as c:
                    c.execute("UPDATE backlog SET state='PASS' WHERE id='one'")
                self.assertEqual(cycle(s,p,q,rows),'FINALIZED')
                self.assertEqual(cycle(s,p,q,rows),'WAITING')
                self.assertEqual(json.loads(s.raw)['task_id'],'two')
    def test_occupied(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); q=ParallelBacklog(p/'queue.db'); s=Store(); s.raw='{"nonce":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","task_id":"old"}'
            row={'root':d,'commit':'fixture','cp':{'id':'new','path':'x','test':'test','objective':'fix'}}
            with patch('scheduled_doc.inventory',return_value={'x':b'old','test':b'tests'}):
                with self.assertRaises(ValueError): cycle(s,p,q,[('new',row)])
            self.assertEqual(json.loads(s.raw)['task_id'],'old')
