import unittest,hashlib
from adversarial_cli import evaluate
class AdversarialTests(unittest.TestCase):
    def test_reject(self):
        inv={'a.mjs':b'x=1'}
        record={'task_id':'T','nonce':'N','revision':1,'suite':'node-budget','edits':[{'path':'a.mjs','before_sha256':hashlib.sha256(b'x=1').hexdigest(),'old':'1','new':'2'}]}
        def runner(staged,checks,expected):
            return {'status':'FAIL','exit_code':1,'failed_assertions':['oversized response blocks subsequent empty response'] if expected==3 else ['exact exhaustion permits empty response']}
        self.assertEqual(evaluate(inv,record,runner)['decision'],'REJECT')
    def test_wrong_baseline(self):
        with self.assertRaises(ValueError):
            evaluate({}, {},lambda *args:{'status':'FAIL','failed_assertions':['import error']})
