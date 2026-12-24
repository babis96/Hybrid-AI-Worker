import os,unittest,tempfile,json,hashlib
from pathlib import Path
from unittest.mock import patch
from cp_service import run
class CPRepairTests(unittest.TestCase):
    def exercise(self,passing):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); source=b'original'; tests=b'tests'
            row={'lane':'free-api','root':d,'commit':'a'*40,'cp':{'id':'fixture','path':'module.mjs','test':'module.test.mjs','objective':'fixture'}}
            def proposal(payload,key,**kw):
                feedback=kw.get('feedback')
                if feedback is not None:
                    self.assertEqual(feedback['diagnostics'],'failure detail')
                    self.assertEqual(feedback['candidate'],'first')
                return json.dumps([{'path':'module.mjs','before_sha256':hashlib.sha256(source).hexdigest(),'replacement':'second' if feedback else 'first'}])
            def evaluate(s,c,t,n,tn,callback):
                callback('failure detail' if c==b'first' else 'second detail')
                return {'status':'PASS' if passing and c==b'second' else 'FAIL'}
            with patch('cp_service.inventory',return_value={'module.mjs':source,'module.test.mjs':tests}),patch('cp_service.check',return_value={'status':'FAIL','executed':3}),patch('cp_service.reserve',return_value=True) as reserve,patch('cp_service.private_read',return_value='fixture-key'),patch('cp_service.generate',side_effect=proposal) as gen,patch('cp_service.evaluate',side_effect=evaluate):
                result=run(p,row)
            self.assertEqual(gen.call_count,2)
            self.assertEqual(reserve.call_count,2)
            self.assertEqual(result['attempts'],2)
            self.assertEqual(result['status'],'PASS' if passing else 'FAIL')
            self.assertEqual((p/'fixture.candidate.json').exists(),passing)
            self.assertEqual((p/'fixture.attempt-1.tap').read_text(),'failure detail')
            if os.name != 'nt': self.assertEqual((p/'fixture.attempt-1.json').stat().st_mode & 0o777,0o600)
    def test_repair_pass(self): self.exercise(True)
    def test_bounded_failure(self): self.exercise(False)
