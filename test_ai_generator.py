import unittest,tempfile
from pathlib import Path
from ledger import Ledger
from ai_generator import generate
from gemini_transport import generate as remote
class GeneratorTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.l=Ledger(Path(d.name)/'db')
        self.t={'task_id':'T','nonce':'N','revision':1,'allowed_keys':['value']}
        self.raw=b'{"scripts":{"test":"playwright test"}}'
    def run_gen(self,answer,confirmed=True):
        return generate(self.t,self.raw,self.l,lambda _:answer,free_confirmed=confirmed)
    def test_valid(self):
        r=self.run_gen('{"test:list":"playwright test --list"}')
        self.assertTrue(r['structural_validation'])
        self.assertFalse(r['tests_executed'])
        self.assertEqual(self.l.read(self.t)[0],'COMPLETE')
    def test_duplicate(self):
        self.test_valid()
        with self.assertRaises(ValueError): self.run_gen('{}')
    def test_bad_patch(self):
        with self.assertRaises(ValueError): self.run_gen('{"test:list":"arbitrary"}')
        self.assertEqual(self.l.read(self.t)[0],'FAILED')
    def test_free_gate(self):
        with self.assertRaises(ValueError): self.run_gen('{}',False)
        self.assertIsNone(self.l.read(self.t))
    def test_budget(self):
        for i in range(10): self.l.reserve(dict(self.t,nonce=str(i)))
        with self.assertRaises(ValueError): self.run_gen('{}')
    def test_remote_gate(self):
        with self.assertRaises(ValueError): remote('prompt','fake')
