import unittest,tempfile,json
from pathlib import Path
from qa_eligibility import eligibility,write_private_new,provision
from test_qa_master_import import RAW
from qa_master_import import candidates

class EligibilityTests(unittest.TestCase):
    def test_missing_suite(self):
        self.assertEqual(eligibility(candidates(RAW)['QBE-001'],[],None),'missing reviewed acceptance scope')
    def test_dependency(self):
        self.assertEqual(eligibility(candidates(RAW)['QBE-003'],[],None),'prerequisite')
    def test_partial(self):
        self.assertEqual(eligibility(candidates(RAW)['QBE-001'],[],{'full_acceptance_verified':False}),'partial acceptance')
    def test_private(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'WORKER_TASKS.json'
            write_private_new(p,{'schema':1,'tasks':[]})
            self.assertEqual(json.loads(p.read_text())['tasks'],[])
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError): write_private_new(p,{})
