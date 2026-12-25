import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from real_dispatch import execute
from live_attempt_gate import digest

class DispatchRegressionTests(unittest.TestCase):
    def check(self,regression=None):
        task={'task_id':'fixture','nonce':'n','revision':'r','suite':'node-budget','commit':'pin','files':['x.mjs']}
        edits=[{'path':'x.mjs'}]
        with tempfile.TemporaryDirectory() as d, patch('real_dispatch.authorize'), patch('real_dispatch.inventory',return_value={}), patch('real_dispatch.propose',return_value=edits), patch('real_dispatch.dispatch',return_value={'status':'PASS','result':{'status':'PASS','exit_code':0}}):
            return execute(task,{'files':['x.mjs']},Path(d),Path(d)/'db',None,None,True,regression=regression,expected_checks=['independent'])
    def test_missing_adapter(self):
        self.assertEqual(self.check()['status'],'FAIL')
    def test_exit_zero_without_checks(self):
        self.assertEqual(self.check(lambda *a:{'status':'PASS','candidate_sha256':digest(a[-1]),'checks':{}})['status'],'FAIL')
    def test_wrong_digest(self):
        self.assertEqual(self.check(lambda *a:{'status':'PASS','candidate_sha256':'wrong','checks':{'independent':{'status':'PASS','exit_code':0,'executed':True}}})['status'],'FAIL')
    def test_valid_adapter_contract(self):
        self.assertEqual(self.check(lambda *a:{'status':'PASS','candidate_sha256':digest(a[-1]),'checks':{'independent':{'status':'PASS','exit_code':0,'executed':True}}})['status'],'PASS')
