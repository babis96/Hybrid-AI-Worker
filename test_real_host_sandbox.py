import unittest,hashlib
from host_regression import regression,PATH,CHECKS,expected_checks
from live_attempt_gate import certify,digest

class RealSandboxOracleTests(unittest.TestCase):
    def test_real_early_exit_and_fake_pass(self):
        for source in ("process.exit(0);","console.log('PASS');process.exit(0);","export function evaluateAction(){return {allowed:true}}"):
            raw=b'old'
            edits=[dict(path=PATH,before_sha256=hashlib.sha256(raw).hexdigest(),old='old',new=source)]
            task=dict(task_id='T',nonce='N',revision=1,suite='node-permission')
            result=regression(task,{'files':[PATH]},{PATH:raw},edits)
            self.assertFalse(certify(CHECKS,result,digest(edits)))
    def test_real_positive_control(self):
        source="export function evaluateAction(p,a){return {allowed:p.status==='ACTIVE' && Date.parse(p.expiresAt)>1700000000000 && p.allowedOrigins.includes(new URL(a.url).origin) && a.method==='GET'}}"
        raw=b'old'
        edits=[dict(path=PATH,before_sha256=hashlib.sha256(raw).hexdigest(),old='old',new=source)]
        task=dict(task_id='T',nonce='N',revision=1,suite='node-permission')
        result=regression(task,{'files':[PATH]},{PATH:raw},edits)
        self.assertTrue(certify(CHECKS,result,digest(edits)),result)
    def test_suite_contracts(self):
        self.assertEqual([len(expected_checks(s)) for s in ('node-budget','node-privacy','node-pricing','node-permission')],[6,6,8,6])
        self.assertEqual(expected_checks('unknown'),())
