import unittest
from real_dispatch import failure_class

class FailureClassTests(unittest.TestCase):
    def test_assertion(self):
        self.assertEqual(failure_class({'status':'FAIL','exit_code':1}),'assertion_failure')
    def test_unknown(self):
        for code in (None,2,124,-9,True):
            self.assertEqual(failure_class({'status':'FAIL','exit_code':code}),'infrastructure_or_unknown')
    def test_gate(self):
        self.assertEqual(failure_class({'status':'FAIL','checks':{'acceptance':{'status':'FAIL','exit_code':124},'adversarial':{'status':'FAIL','exit_code':1}}}),'infrastructure_or_unknown')
