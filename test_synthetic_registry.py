import unittest,tempfile,json,shutil
from pathlib import Path
from approved_inbox import receive
from synthetic_registry import registry,execute
@unittest.skipUnless(shutil.which('bwrap'),'sandbox unavailable')
class SyntheticRegistryTests(unittest.TestCase):
    def test_three_real(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d,'receipts.db'); reg=registry()
            for a in reg.values():
                p={k:a[k] for k in ('task_id','nonce','revision','source_sha256')}
                p['replacement']=a['source'].replace(' > ',' >= ')
                raw=json.dumps(p)
                r=receive(raw,reg,db,execute)
                self.assertEqual(r['status'],'PASS')
                self.assertEqual(r['baseline']['status'],'FAIL')
                self.assertEqual(receive(raw,reg,db,lambda *a:self.fail('reexecuted')),r)
