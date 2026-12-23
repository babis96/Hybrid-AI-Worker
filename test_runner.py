import unittest
from runner import execute

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.t={'task_id':'T1','nonce':'N1','revision':1,'allowed_keys':['b']}
        self.p=[{'op':'add','key':'b','value':2}]
    def test_child(self):
        self.assertEqual(execute(self.t,{},self.p)['document'],{'b':2})
    def test_rejection(self):
        self.p[0]['key']='blocked'
        self.assertEqual(execute(self.t,{},self.p)['status'],'REJECTED')
    def test_input_limit(self):
        with self.assertRaises(ValueError): execute(self.t,{'a':'x'*17000},self.p)
    def test_timeout(self):
        self.assertEqual(execute(self.t,{},self.p,timeout=0.000001)['status'],'TIMEOUT')
    def test_timeout_limit(self):
        with self.assertRaises(ValueError): execute(self.t,{},self.p,timeout=6)
    def test_original(self):
        d={}
        execute(self.t,d,self.p)
        self.assertEqual(d,{})
