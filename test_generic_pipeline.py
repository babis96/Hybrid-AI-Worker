import unittest,json,subprocess
from unittest.mock import patch
from pathlib import Path
from generic_generator import generate
from generic_executor import execute
from task_policy import plan
class GenericPipelineTests(unittest.TestCase):
    def setUp(self):
        self.inventory={'a.py':b'x=1','b.py':b'y=1','test_ab.py':b'import unittest\nfrom a import x\nfrom b import y\nclass T(unittest.TestCase):\n def test_sum(self): self.assertEqual(x+y,4)\n'}
        self.policy={'files':{'a.py','b.py'},'suites':{'unit':{'modules':['test_ab'],'expected':1}}}
        self.task={'task_id':'T','nonce':'N','revision':1,'objective':'increase both','files':['a.py','b.py'],'suite':'unit'}
        self.patch=[{'path':k,'before_sha256':v,'replacement':self.inventory[k].decode().replace('1','2')} for k,v in plan(self.task,self.inventory,self.policy)['sources'].items()]
    def test_generate(self):
        self.assertEqual(generate(self.task,self.inventory,self.policy,lambda _:json.dumps(self.patch),lambda _:True,approved_disclosure=True),self.patch)
    def test_no_disclosure(self):
        with self.assertRaises(ValueError): generate(self.task,self.inventory,self.policy,lambda _:self.fail(),lambda _:True)
    def test_no_budget(self):
        with self.assertRaises(ValueError): generate(self.task,self.inventory,self.policy,lambda _:self.fail(),lambda _:False,approved_disclosure=True)
    def test_no_approval(self):
        with self.assertRaises(ValueError): execute(self.task,self.inventory,self.policy,self.patch)
    def test_no_sandbox(self):
        with patch('generic_executor.shutil.which',return_value=None):
            with self.assertRaises(RuntimeError): execute(self.task,self.inventory,self.policy,self.patch,approved=True)
    def test_staging_and_cleanup(self):
        roots=[]
        def run(cmd,**kw):
            root=Path(cmd[cmd.index('/work')-1]); roots.append(root)
            self.assertEqual((root/'a.py').read_text(),'x=2')
            self.assertEqual((root/'b.py').read_text(),'y=2')
            self.assertIn('--unshare-all',cmd)
            self.assertIn('--clearenv',cmd)
            kw['stdout'].write(b'Ran 1 test in 0.001s\nOK\n')
            return subprocess.CompletedProcess(cmd,0)
        with patch('generic_executor.shutil.which',return_value='/usr/bin/bwrap'),patch('generic_executor.subprocess.run',side_effect=run):
            self.assertEqual(execute(self.task,self.inventory,self.policy,self.patch,approved=True)['status'],'PASS')
        self.assertFalse(roots[0].exists())
        self.assertEqual(self.inventory['a.py'],b'x=1')
