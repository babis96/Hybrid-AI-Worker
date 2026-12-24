import unittest
from qa_master_import import candidates,manifest
RAW="""## Canonical business requirements in existing dependency order
| 1 | QBE-001 | A | none | Inventory | anchor | extend | UNVERIFIED |
| 2 | QBE-003 | A | QBE-001 | Architecture | anchor | extend | UNVERIFIED |
## Other
"""
class ImportTests(unittest.TestCase):
    def test_dependencies(self):
        self.assertEqual(candidates(RAW)['QBE-003']['dependencies'],['QBE-001'])
    def test_no_automatic_approval(self):
        self.assertEqual(manifest(RAW,[],{}),{'schema':1,'tasks':[]})
    def test_duplicate(self):
        with self.assertRaises(ValueError): candidates(RAW.replace('QBE-003','QBE-001'))
