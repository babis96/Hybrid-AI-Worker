import unittest,tempfile
from pathlib import Path
from qa_master_bootstrap import plan,approve,execute
from qa_eligibility import digest
from qa_inventory import PATHS,PIN
class BootstrapTests(unittest.TestCase):
    def test_approval_and_inventory(self):
        p=plan({'QBE-001':{'id':'QBE-001','dependencies':[],'status':'UNVERIFIED'}})
        report={'pin':PIN,'files':{x:{'sha':'a'*40,'interfaces':['test']} for x in PATHS},'branches':{'test':'b'*40}}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(ValueError): approve(root,p,'wrong')
            approve(root,p,'APPROVE '+digest(p))
            with self.assertRaises(ValueError): execute(root,{**p,'delivery':True},lambda:report)
            result=execute(root,p,lambda:report)
            self.assertEqual(result['status'],'PASS')
            self.assertIs(result['parent_certified'],False)
            self.assertTrue((root/'certificate.json').exists())
    def test_dependency(self):
        with self.assertRaises(ValueError): plan({'QBE-001':{'dependencies':['missing'],'status':'UNVERIFIED'}})
