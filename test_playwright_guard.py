import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from playwright_guard import list_tests
class GuardTests(unittest.TestCase):
    def test_missing_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): list_tests(d,d)
    def test_missing_sandbox(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); cli=p/'@playwright/test/cli.js'; cli.parent.mkdir(parents=True); cli.touch()
            with patch('playwright_guard.shutil.which',return_value=None):
                with self.assertRaisesRegex(ValueError,'sandbox unavailable'): list_tests(p,p)
    def test_no_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); deps=p/'deps'; cli=deps/'@playwright/test/cli.js'; cli.parent.mkdir(parents=True); cli.touch()
            with patch('playwright_guard.shutil.which',side_effect=['/usr/bin/bwrap','/usr/bin/node']),patch('playwright_guard.subprocess.run',side_effect=TimeoutError) as run:
                with self.assertRaises(TimeoutError): list_tests(p,deps)
                run.assert_called_once()
                cmd=run.call_args.args[0]
                self.assertIn('--unshare-all',cmd)
                self.assertIn('--clearenv',cmd)
                self.assertIn('--ro-bind',cmd)
