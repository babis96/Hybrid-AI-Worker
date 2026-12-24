import unittest,tempfile,subprocess,hashlib,json
from pathlib import Path
from pinned_inventory import inventory
from anchored_provider import propose
class PinnedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
        def git(*args): return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.DEVNULL)
        git('init','-q'); (self.root/'a.py').write_text('x=1'); git('add','a.py'); git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture')
        self.commit=git('rev-parse','HEAD').decode().strip()
        self.t={'task_id':'T','nonce':'N','revision':1,'repository':'fixture/repo','branch':'test','commit':self.commit,'files':['a.py'],'suite':'python','objective':'change value'}
        self.a={k:self.t[k] for k in ('repository','branch','commit','files','suite')}; self.a.update(disclosure=True,task_sha256=hashlib.sha256(json.dumps(self.t,sort_keys=True,separators=(',',':')).encode()).hexdigest())
    def test_pinned(self):
        (self.root/'a.py').write_text('dirty')
        self.assertEqual(inventory(self.root,self.commit,['a.py'],['a.py']),{'a.py':b'x=1'})
    def test_denied(self):
        with self.assertRaises(ValueError): inventory(self.root,self.commit,['a.py'],[])
    def test_provider(self):
        def provider(payload): return json.dumps([{'path':'a.py','before_sha256':hashlib.sha256(b'x=1').hexdigest(),'old':'1','new':'2'}])
        db=self.root/'budget.db'
        self.assertEqual(propose(self.t,self.a,self.root,db,provider,1,True)[0]['new'],'2')
        with self.assertRaises(ValueError): propose(self.t,self.a,self.root,db,lambda _:self.fail(),1,True)
    def test_no_consent(self):
        with self.assertRaises(ValueError): propose(self.t,self.a,self.root,self.root/'budget.db',lambda _:self.fail(),1,False)
