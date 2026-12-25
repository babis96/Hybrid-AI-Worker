import subprocess,tempfile,unittest
from pathlib import Path
from pinned_workspace import workspace
from pinned_inventory import inventory
class PinnedWorkspaceTests(unittest.TestCase):
    def test_old_commit_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(['git','-C',d,*args]).decode().strip()
            git('init','-q')
            git('config','user.name','Fixture'); git('config','user.email','fixture@example.invalid')
            (root/'x.py').write_text('old')
            git('add','.'); git('commit','-qm','old'); pin=git('rev-parse','HEAD')
            (root/'x.py').write_text('new')
            git('commit','-qam','new'); head=git('rev-parse','HEAD')
            task={'commit':pin,'files':['x.py']}
            with self.assertRaises(ValueError): inventory(root,pin,['x.py'],['x.py'])
            with workspace(root,task,task) as target:
                self.assertEqual(inventory(target,pin,['x.py'],['x.py']),{'x.py':b'old'})
            self.assertFalse(target.exists())
            self.assertEqual(git('rev-parse','HEAD'),head)
