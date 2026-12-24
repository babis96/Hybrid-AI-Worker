import unittest,tempfile,json,shutil
from pathlib import Path
from local_proposal import read_proposal
from proposal_import import PREFIX
from scheduled_trial import TASK,execute
from dispatch_checkpoint import deliver
class Store:
    def __init__(self): self.lines={}
    def ensure_line(self,c,m,l):
        if (c,m) in self.lines: assert self.lines[c,m]==l
        self.lines[c,m]=l
class LocalTests(unittest.TestCase):
    def test_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d,'proposal.txt')
            p.write_text('x'*4097)
            with self.assertRaises(ValueError): read_proposal(p)
            link=Path(d,'link'); link.symlink_to(p)
            with self.assertRaises(OSError): read_proposal(link)
    @unittest.skipUnless(shutil.which('bwrap'),'sandbox unavailable')
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d,'proposal.txt')
            proposal=dict({k:TASK[k] for k in ('task_id','nonce','revision','source_sha256')},replacement=TASK['source'].replace(' > ',' >= '))
            p.write_text(PREFIX+json.dumps(proposal))
            s=Store(); db=Path(d,'ledger.db')
            r=deliver(s,db,read_proposal(p),execute)
            self.assertEqual(r['status'],'PASS')
            self.assertEqual(r['baseline']['status'],'FAIL')
            self.assertEqual(len(s.lines),2)
            self.assertEqual(deliver(s,db,read_proposal(p),lambda _:self.fail('reexecuted')),r)
