import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from safe_reuse import provision,stage,route
from permission_reuse import CASES,BLOBS,PINS
from qa_eligibility import digest
class SafeReuseTests(unittest.TestCase):
    def report(self):
        return {'decision':'REUSE','results':{'baseline':dict.fromkeys(CASES,False),'candidate':dict.fromkeys(CASES,True)}}
    def test_approval(self):
        with self.assertRaises(ValueError): provision(self.report(),'yes')
    def test_route(self):
        def forbidden(row): self.fail('AI called')
        self.assertEqual(route({'reuse':True},forbidden,lambda row: 'local'),'local')
        with self.assertRaises(ValueError): route({'reuse':False},forbidden,forbidden)
    def test_stage_and_rollback(self):
        r=self.report(); a=provision(r,'APPROVE '+digest(r))
        def reader(pin,path):
            role=next(k for k,v in PINS.items() if v==pin)
            return role.encode(),BLOBS[role]
        def runner(raw): return r['results'][raw.decode()]
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)
            with patch('safe_reuse.write_private_new',side_effect=OSError('fixture')):
                with self.assertRaises(OSError): stage(r,a,p,lambda:r,reader,runner)
            self.assertFalse((p/'candidate.mjs').exists())
            result=stage(r,a,p,lambda:r,reader,runner)
            self.assertEqual(result['gemini_calls'],0)
            self.assertEqual((p/'candidate.mjs').read_bytes(),b'candidate')
            with self.assertRaises(FileExistsError): stage(r,a,p,lambda:r,reader,runner)
    def test_drift(self):
        r=self.report(); a=provision(r,'APPROVE '+digest(r))
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError): stage(r,a,td,lambda:r,lambda *args:(b'x','bad'))
