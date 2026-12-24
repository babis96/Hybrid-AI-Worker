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
            result=execute(f.t,f.a,f.root,f.root/'budget.db',provider,runner,True)
            self.assertEqual(result['status'],'PASS')
            self.assertEqual(len(calls),2)
            self.assertEqual(calls[1][0]['status'],'FAIL')
        finally: f.doCleanups()
