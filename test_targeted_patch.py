import unittest
from targeted_patch import discovery_patch,expand
from discovery_repair import validate_config
class TargetedTests(unittest.TestCase):
    def test_preserve(self):
        s="prefix\n  testDir: 'tests',\nsuffix"
        r=discovery_patch(s,"  testDir: 'tests',\n  testMatch: '**/*.spec.ts',")
        validate_config(s,r)
        self.assertTrue(r.startswith('prefix')); self.assertTrue(r.endswith('suffix'))
    def test_ambiguous(self):
        with self.assertRaises(ValueError): expand('aa','a','b')
    def test_wrong(self):
        with self.assertRaises(ValueError): discovery_patch("  testDir: 'tests',",'bad')
