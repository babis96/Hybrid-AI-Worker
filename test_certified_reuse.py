import unittest
from unittest.mock import patch
from certified_reuse import gate,EXPECTED
class GateTests(unittest.TestCase):
    def test_bad_evidence(self):
        for result in ({},dict.fromkeys(EXPECTED,False),dict.fromkeys(EXPECTED,1),dict.fromkeys(EXPECTED,'SKIP')):
            with patch('certified_reuse.certify',return_value=result),patch('certified_reuse.run') as run:
                with self.assertRaises(ValueError): gate()
                run.assert_not_called()
    def test_missing_inheritance(self):
        with patch('certified_reuse.certify',return_value=dict.fromkeys(EXPECTED,True)),patch('certified_reuse.run',return_value={}):
            with self.assertRaises(ValueError): gate()
