
from live_attempt_gate import digest as attempt_digest

def fixture_regression(task,approval,inv,edits):
    from targeted_patch import expand
    candidate=expand(inv['a.py'].decode(),edits[0]['old'],edits[0]['new'])
    ok=candidate=='x=2'
    return {'status':'PASS' if ok else 'FAIL','candidate_sha256':attempt_digest(edits),'checks':{'fixture':{'status':'PASS' if ok else 'FAIL','exit_code':0 if ok else 1,'executed':True}}}
import unittest,tempfile,json,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from ledger import Ledger
from shared_budget import reserve
from real_dispatch import execute,SAFE_CASES
import test_pinned_provider
class HW025(unittest.TestCase):
    def test_mixed(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'db'; ledger=Ledger(db)
            def call(i):
                t={'task_id':str(i),'nonce':'N','revision':1,'allowed_keys':['x']}
                return bool(ledger.reserve_budget(t,ai=True)) if i%2 else reserve(db,str(i))
            with ThreadPoolExecutor(max_workers=8) as pool:
                self.assertEqual(sum(pool.map(call,range(16))),2)
            self.assertTrue(ledger.reserve_budget({'task_id':'synthetic','nonce':'N','revision':1,'allowed_keys':['x']}))
    def test_gate_and_feedback(self):
        f=test_pinned_provider.PinnedTests('test_pinned'); f.setUp()
        try:
            f.t['suite']='node-budget'; f.a['suite']='node-budget'
            f.a['task_sha256']=hashlib.sha256(json.dumps(f.t,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            calls=[]
            def provider(payload,history):
                calls.append(history)
                return json.dumps([{'path':'a.py','before_sha256':hashlib.sha256(b'x=1').hexdigest(),'old':'1','new':'3' if not history else '2'}])
            def qa(staged,checks,count):
                fail=count==6 and staged['a.py']==b'x=3'
                return {'status':'FAIL' if fail else 'PASS','exit_code':int(fail),'failed_assertions':[SAFE_CASES[3],'untrusted text'] if fail else []}
            with patch('real_dispatch.acceptance',side_effect=qa) as mocked:
                result=execute(f.t,f.a,f.root,f.root/'budget.db',provider,lambda _:self.fail('bypass'),True,regression=fixture_regression,expected_checks=['fixture'])
            self.assertEqual(mocked.call_count,4)
            self.assertEqual(result['status'],'PASS')
            self.assertEqual(calls[1][0]['failed_cases'],[SAFE_CASES[3]])
        finally: f.doCleanups()
