import unittest,tempfile,os,json
from pathlib import Path
from oauth_transport import private_read,private_write,process
from ledger import Ledger
class OAuthTests(unittest.TestCase):
    def test_private_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'token'
            private_write(p,'fixture')
            self.assertEqual(private_read(p),'fixture')
            self.assertEqual(p.stat().st_mode&0o777,0o600)
    def test_public_file_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'token'
            p.write_text('fixture')
            p.chmod(0o644)
            with self.assertRaises(ValueError): private_read(p)
    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'token'
            private_write(p,'fixture')
            q=Path(d)/'link'
            q.symlink_to(p)
            with self.assertRaises(OSError): private_read(q)
    def test_private_scope_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): process(json.dumps({'scope':'private'}),Ledger(Path(d)/'db'))
