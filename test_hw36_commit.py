import unittest,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
import hw36_commit as c
class CommitTests(unittest.TestCase):
    def test_commit_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(['git','-C',d,*args]).decode().strip()
            git('init');git('config','user.name','Test');git('config','user.email','test@localhost')
            p=root/c.PATH;p.parent.mkdir();p.write_text('old\n')
            git('add','.');git('commit','-m','base');base=git('rev-parse','HEAD')
            git('branch',c.BRANCH,base)
            with patch.object(c,'BASE',base),patch.object(c,'task',return_value={'source':'old\n'}),patch.object(c,'evaluate',return_value=(b'new\n',{})):
                a=c.commit_candidate(root,'synthetic')
                b=c.commit_candidate(root,'synthetic')
                self.assertEqual(a,b)
                self.assertEqual(git('rev-parse','HEAD'),base)
                self.assertEqual(git('diff','--name-only',base,a['commit']),c.PATH)
                self.assertEqual(p.read_text(),'old\n')
            with patch.object(c,'BASE',base),patch.object(c,'task',return_value={'source':'old\n'}),patch.object(c,'evaluate',return_value=(b'other\n',{})):
                with self.assertRaisesRegex(ValueError,'existing bytes mismatch'): c.commit_candidate(root,'synthetic')
