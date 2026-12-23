import unittest,tempfile,json
from pathlib import Path
from oneshot_inbox import scan,run
from proposal_import import PREFIX
from scheduled_trial import TASK
class InboxTests(unittest.TestCase):
    def fixture(self,p):
        p.write_text(PREFIX+json.dumps(dict({k:TASK[k] for k in ('task_id','nonce','revision','source_sha256')},replacement=TASK['source'])))
    def test_scan(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); self.fixture(p/'hw31-proposal.txt')
            (p/'hw31-proposal (1).txt').symlink_to(p/'hw31-proposal.txt')
            (p/'other.txt').write_text('ignore')
            self.assertEqual([x.name for x in scan(p)],['hw31-proposal.txt'])
    def test_limit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for i in range(4): self.fixture(p/f'hw31-proposal ({i}).txt')
            with self.assertRaises(ValueError): scan(p)
    def test_stop(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for i in range(2): self.fixture(p/f'hw31-proposal ({i}).txt')
            self.assertEqual(len(run(p,lambda path,t:1)),1)
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(d,lambda *a:self.fail('unexpected execution')),[])
