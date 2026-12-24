import unittest,hashlib
from dispatcher import dispatch
class DispatcherTests(unittest.TestCase):
    def setUp(self):
        self.inv={'a.py':b'x=1'}
        self.task={'task_id':'T','nonce':'N','revision':1,'suite':'python','edits':[{'path':'a.py','before_sha256':hashlib.sha256(b'x=1').hexdigest(),'old':'1','new':'2'}]}
    def test_routes(self):
        for suite in ('python','node','playwright'):
            self.task['suite']=suite
            def run(staged):
                self.assertEqual(staged['a.py'],b'x=2')
                return {'status':'PASS'}
            self.assertEqual(dispatch(self.task,self.inv,{suite:{'a.py'}},{suite:run})['suite'],suite)
        self.assertEqual(self.inv['a.py'],b'x=1')
    def test_stale(self):
        self.task['edits'][0]['before_sha256']='bad'
        with self.assertRaises(ValueError): dispatch(self.task,self.inv,{'python':{'a.py'}},{'python':lambda _:self.fail()})
    def test_denied(self):
        with self.assertRaises(ValueError): dispatch(self.task,self.inv,{}, {})
    def test_duplicate(self):
        self.task['edits']*=2
        with self.assertRaises(ValueError): dispatch(self.task,self.inv,{'python':{'a.py'}},{'python':lambda _:self.fail()})
