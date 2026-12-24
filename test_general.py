import unittest
from contracts import validate_task,result
from patch_engine import apply

class GeneralTests(unittest.TestCase):
    def setUp(self):
        self.t={'task_id':'T1','nonce':'N1','revision':1,'allowed_keys':['a','b']}
        self.d={'a':1}
        self.p=[{'op':'add','key':'b','value':2}]
    def test_add(self): self.assertEqual(apply(self.t,self.d,self.p)[0],{'a':1,'b':2})
    def test_replace(self): self.assertEqual(apply(self.t,self.d,[{'op':'replace','key':'a','value':3}])[0],{'a':3})
    def test_immutable(self):
        apply(self.t,self.d,self.p)
        self.assertEqual(self.d,{'a':1})
    def test_identity(self): self.assertEqual(apply(self.t,self.d,self.p)[1]['nonce'],'N1')
    def test_bad_revision(self):
        self.t['revision']=True
        with self.assertRaises(ValueError): validate_task(self.t)
    def test_bad_nonce(self):
        self.t['nonce']='../x'
        with self.assertRaises(ValueError): validate_task(self.t)
    def test_blocked_key(self):
        self.p[0]['key']='secret'
        with self.assertRaises(ValueError): apply(self.t,self.d,self.p)
    def test_duplicate(self):
        with self.assertRaises(ValueError): apply(self.t,self.d,self.p*2)
    def test_existing(self):
        self.p[0]['key']='a'
        with self.assertRaises(ValueError): apply(self.t,self.d,self.p)
    def test_atomic(self):
        with self.assertRaises(ValueError): apply(self.t,self.d,self.p+[{'op':'add','key':'c','value':1}])
        self.assertEqual(self.d,{'a':1})
    def test_nested(self):
        self.p[0]['value']={}
        with self.assertRaises(ValueError): apply(self.t,self.d,self.p)
    def test_result(self):
        with self.assertRaises(ValueError): result(self.t,'REJECTED',1)
