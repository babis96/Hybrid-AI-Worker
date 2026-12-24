import unittest,json,hashlib
from github_proposal import propose
class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.raw=b'{"scripts":{"test":"playwright test"}}'
        self.allowed={('example/repo','feature','package.json')}
        self.task={'scope':'github-proposal','task_id':'T','nonce':'N','revision':1,'repository':'example/repo','branch':'feature','path':'package.json','blob_sha':hashlib.sha1(b'blob '+str(len(self.raw)).encode()+b'\0'+self.raw).hexdigest(),'objective':'list tests','patch':[{'op':'add','path':'/scripts/test:list','value':'playwright test --list'}]}
    def run_proposal(self):
        return propose(self.task,lambda *a:self.raw,self.allowed)
    def test_valid(self):
        self.assertEqual(self.run_proposal()['status'],'PROPOSED')
    def test_stale(self):
        self.raw+=b' '
        with self.assertRaises(ValueError): self.run_proposal()
    def test_main(self):
        self.task['branch']='main'
        with self.assertRaises(ValueError): self.run_proposal()
    def test_wrong_path(self):
        self.task['path']='secret'
        with self.assertRaises(ValueError): self.run_proposal()
    def test_command(self):
        self.task['patch'][0]['value']='arbitrary'
        with self.assertRaises(ValueError): self.run_proposal()
