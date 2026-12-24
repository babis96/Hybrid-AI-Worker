import unittest,hashlib
from task_policy import plan,validate_patch,evaluate,path_ok
class TaskPolicyTests(unittest.TestCase):
    def setUp(self):
        self.inventory={'src/a.py':b'x=1','src/b.py':b'y=2'}
        self.policy={'files':set(self.inventory),'suites':{'unit'}}
        self.task={'task_id':'T','nonce':'N','revision':1,'objective':'change value','files':['src/a.py'],'suite':'unit'}
    def test_dynamic(self):
        self.task['files']=['src/b.py']
        self.assertEqual(set(plan(self.task,self.inventory,self.policy)['sources']),{'src/b.py'})
    def test_traversal(self):
        for p in ('../a.py','/a.py','.git/a.py','a//b.py'):
            self.assertFalse(path_ok(p))
    def test_suite(self):
        self.task['suite']='shell'
        with self.assertRaises(ValueError): plan(self.task,self.inventory,self.policy)
    def test_patch(self):
        p=plan(self.task,self.inventory,self.policy)
        op={'path':'src/a.py','before_sha256':p['sources']['src/a.py'],'replacement':'x=2'}
        self.assertEqual(validate_patch(p,[op],self.inventory),{'src/a.py':b'x=2'})
        self.inventory['src/a.py']=b'x=3'
        with self.assertRaises(ValueError): validate_patch(p,[op],self.inventory)
    def test_scope(self):
        self.task['files']=['other.py']
        with self.assertRaises(ValueError): plan(self.task,self.inventory,self.policy)
    def test_evidence(self):
        self.assertEqual(evaluate(0,2,2),'PASS')
        self.assertEqual(evaluate(0,0,2),'FAIL')
        self.assertEqual(evaluate(1,2,2),'FAIL')
