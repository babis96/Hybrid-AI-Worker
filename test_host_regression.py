import hashlib,unittest,subprocess
from unittest.mock import patch
from host_regression import regression,PATH,CHECKS
from live_attempt_gate import certify,digest

class HostOracleTests(unittest.TestCase):
    def check(self,outputs):
        raw=b'old'
        edits=[dict(path=PATH,before_sha256=hashlib.sha256(raw).hexdigest(),old='old',new='new')]
        task=dict(task_id='T',nonce='N',revision=1,suite='node-permission')
        with patch('host_regression.run',side_effect=[subprocess.CompletedProcess([],0,x,'') for x in outputs]) as runner:
            result=regression(task,{'files':[PATH]},{PATH:raw},edits)
            self.assertEqual(runner.call_count,6)
        return certify(CHECKS,result,digest(edits))
    def test_early_exit(self):
        self.assertFalse(self.check(['']*6))
    def test_forged_pass(self):
        self.assertFalse(self.check(['PASS']*6))
    def test_constant_true(self):
        self.assertFalse(self.check(['true']*6))
    def test_expected_values(self):
        self.assertTrue(self.check(['true']+['false']*5))
