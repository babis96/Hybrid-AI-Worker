import unittest
from engine import apply_patch

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.doc = {'scripts': {'test': 'playwright test'}}
        self.patch = [{'op':'add','path':'/scripts/test:list','value':'playwright test --list'}]
    def test_apply(self):
        self.assertEqual(apply_patch(self.doc,self.patch)['scripts']['test:list'],'playwright test --list')
    def test_original(self):
        apply_patch(self.doc,self.patch)
        self.assertNotIn('test:list',self.doc['scripts'])
    def test_duplicate(self):
        with self.assertRaises(ValueError): apply_patch(apply_patch(self.doc,self.patch),self.patch)
    def test_path(self):
        self.patch[0]['path']='/scripts/test'
        with self.assertRaises(ValueError): apply_patch(self.doc,self.patch)
    def test_command(self):
        self.patch[0]['value']='curl example.com'
        with self.assertRaises(ValueError): apply_patch(self.doc,self.patch)
    def test_extra(self):
        with self.assertRaises(ValueError): apply_patch(self.doc,self.patch*2)
    def test_invalid_document(self):
        with self.assertRaises(ValueError): apply_patch({},self.patch)
