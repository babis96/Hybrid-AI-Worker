import unittest,copy
from qa_inventory import verify,decompose,PATHS,PIN

class InventoryTests(unittest.TestCase):
    def fixture(self):
        return {'pin':PIN,'files':{p:{'sha':'a'*40,'interfaces':['test']} for p in PATHS},'branches':{'review':'b'*40}}
    def test_subset(self):
        r=self.fixture()
        self.assertFalse(verify(r,copy.deepcopy(r))['parent_certified'])
    def test_tamper(self):
        r=self.fixture(); other=copy.deepcopy(r); other['branches']['review']='c'*40
        with self.assertRaises(ValueError): verify(r,other)
    def test_missing(self):
        r=self.fixture(); r['files'].pop(PATHS[0])
        with self.assertRaises(ValueError): verify(r,r)
    def test_dependencies(self):
        rows=decompose()
        self.assertEqual(rows[1]['dependencies'],[rows[0]['id']])
        self.assertEqual(rows[2]['dependencies'],[rows[1]['id']])
