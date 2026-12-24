import unittest,json
from proposal_import import parse,PREFIX
from scheduled_trial import TASK
class ImportTests(unittest.TestCase):
    def fixture(self):
        return dict({k:TASK[k] for k in ('task_id','nonce','revision','source_sha256')},replacement=TASK['source'])
    def test_valid(self):
        p=self.fixture(); self.assertEqual(parse(PREFIX+json.dumps(p)),p)
    def test_wrong_digest(self):
        p=self.fixture(); p['source_sha256']='0'*64
        with self.assertRaises(ValueError): parse(PREFIX+json.dumps(p))
    def test_duplicate(self):
        with self.assertRaises(ValueError): parse(PREFIX+'{"revision":1,"revision":1}')
    def test_bool_revision(self):
        p=self.fixture(); p['revision']=True
        with self.assertRaises(ValueError): parse(PREFIX+json.dumps(p))
