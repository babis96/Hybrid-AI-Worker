
from live_attempt_gate import digest as attempt_digest

def fixture_regression(task,approval,inv,edits):
    from targeted_patch import expand
    candidate=expand(inv['a.py'].decode(),edits[0]['old'],edits[0]['new'])
    ok=candidate=='x=2'
    return {'status':'PASS' if ok else 'FAIL','candidate_sha256':attempt_digest(edits),'checks':{'fixture':{'status':'PASS' if ok else 'FAIL','exit_code':0 if ok else 1,'executed':True}}}
import json,hashlib
import test_pinned_provider
from real_dispatch import execute
import unittest
class RepairIntegration(unittest.TestCase):
    def test_repair(self):
        f=test_pinned_provider.PinnedTests('test_pinned'); f.setUp()
        try:
            calls=[]
            def provider(payload,history):
                calls.append(history)
                return json.dumps([{'path':'a.py','before_sha256':hashlib.sha256(b'x=1').hexdigest(),'old':'1','new':'3' if not history else '2'}])
            def runner(staged):
                ok=staged['a.py']==b'x=2'
                return {'status':'PASS' if ok else 'FAIL','exit_code':0 if ok else 1}
            result=execute(f.t,f.a,f.root,f.root/'budget.db',provider,runner,True,regression=fixture_regression,expected_checks=['fixture'])
            self.assertEqual(result['status'],'PASS')
            self.assertEqual(len(calls),2)
            self.assertEqual(calls[1][0]['status'],'FAIL')
        finally: f.doCleanups()
