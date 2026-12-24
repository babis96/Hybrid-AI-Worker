import unittest,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
from approved_worktree import apply,PATCH
class WorktreeTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.p=Path(d.name)
        self.git('init','-b','feature')
        (self.p/'package.json').write_text('{"scripts":{"test":"playwright test"}}')
        self.git('add','package.json')
        self.git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-m','fixture')
        self.a={'branch':'feature','commit':self.git('rev-parse','HEAD').strip(),'blob_sha':self.git('rev-parse','HEAD:package.json').strip(),'patch':PATCH,'approved':True}
    def git(self,*args):
        return subprocess.check_output(['git','-C',str(self.p),*args],stderr=subprocess.STDOUT,text=True)
    def clean(self):
        self.assertEqual(self.git('status','--porcelain'),'')
        self.assertEqual(self.git('worktree','list','--porcelain').count('worktree '),1)
        self.assertEqual(self.git('rev-parse','HEAD').strip(),self.a['commit'])
    def test_apply(self):
        self.assertEqual(apply(self.p,self.a)['status'],'VALIDATED')
        self.clean()
    def test_unapproved(self):
        with self.assertRaises(ValueError): apply(self.p,dict(self.a,approved=False))
        self.clean()
    def test_main(self):
        with self.assertRaises(ValueError): apply(self.p,dict(self.a,branch='main'))
        self.clean()
    def test_stale(self):
        with self.assertRaises(ValueError): apply(self.p,dict(self.a,blob_sha='0'*40))
        self.clean()
    def test_wrong_patch(self):
        with self.assertRaises(ValueError): apply(self.p,dict(self.a,patch=[]))
        self.clean()
    def test_rollback(self):
        import approved_worktree as m
        real=m.git
        def fail(repo,*args):
            if args[0]=='diff': raise RuntimeError('injected validation failure')
            return real(repo,*args)
        with patch.object(m,'git',side_effect=fail):
            with self.assertRaises(RuntimeError): apply(self.p,self.a)
        self.clean()
