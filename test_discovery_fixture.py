import unittest
from discovery_fixture import fixture,inventory_gate
class DiscoveryFixtureTests(unittest.TestCase):
    def setUp(self):
        self.base={'status':'PASS','exit_code':0,'listed_names':['smoke.spec.ts'],'listed_files':1,'listed_tests':100}
        self.expected={'smoke.spec.ts','api.spec.ts','pricing.spec.ts','sandbox.spec.ts'}
        self.full={'status':'PASS','exit_code':0,'listed_names':sorted(self.expected),'listed_files':4,'listed_tests':120}
    def test_pass(self): self.assertTrue(inventory_gate(self.base,self.full,self.expected))
    def test_missing(self):
        self.full['listed_names'].pop()
        self.assertFalse(inventory_gate(self.base,self.full,self.expected))
    def test_exit(self):
        self.full['exit_code']=1
        self.assertFalse(inventory_gate(self.base,self.full,self.expected))
    def test_baseline(self):
        self.base['listed_tests']=99
        self.assertFalse(inventory_gate(self.base,self.full,self.expected))
    def test_fixture(self):
        s=fixture()['sites'][0]
        self.assertTrue(s['sandbox']['approved'])
        self.assertTrue(s['baseURL'].startswith('http://127.0.0.1:'))
        self.assertTrue(s['api'] and s['pricing']['cases'])
