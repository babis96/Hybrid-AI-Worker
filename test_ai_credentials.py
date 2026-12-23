import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from ai_cli import credential
class CredentialTests(unittest.TestCase):
    def test_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with patch('ai_cli.getpass.getpass',return_value='synthetic-key') as prompt:
                self.assertEqual(credential(p,'test.key','key'), 'synthetic-key')
                self.assertEqual(credential(p,'test.key','key'), 'synthetic-key')
                self.assertEqual(prompt.call_count,1)
                self.assertEqual((p/'test.key').stat().st_mode & 0o777,0o600)
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            with patch('ai_cli.getpass.getpass',return_value=''):
                with self.assertRaises(ValueError): credential(Path(d),'test.key','key')
    def test_unsafe(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'test.key').write_text('fake'); (p/'test.key').chmod(0o644)
            with self.assertRaises(ValueError): credential(p,'test.key','key')
