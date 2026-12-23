import unittest,tempfile,json,hashlib
from pathlib import Path
from approved_inbox import receive
class RegistryTests(unittest.TestCase):
    def test_three(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d,'receipts.db'); registry={}; proposals=[]; calls=[]
            for i in range(3):
                source=f'value={i}'
                p=dict(task_id=f'TASK-{i}',nonce='N1',revision=1,source_sha256=hashlib.sha256(source.encode()).hexdigest(),replacement=f'value={i+1}')
                registry[p['task_id']+'::N1']=dict(p,source=source)
                proposals.append(p)
            def execute(a,p):
                calls.append(p['task_id']); return {'status':'PASS','task_id':p['task_id']}
            for p in proposals:
                self.assertEqual(receive(json.dumps(p),registry,db,execute)['status'],'PASS')
            for p in proposals: receive(json.dumps(p),registry,db,execute)
            self.assertEqual(len(calls),3)
            with self.assertRaises(ValueError): receive(json.dumps(dict(proposals[0],replacement='other')),registry,db,execute)
