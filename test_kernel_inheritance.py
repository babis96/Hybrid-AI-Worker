import unittest
from linux_reuse_sandbox import run
class InheritanceTests(unittest.TestCase):
    def test_inherited(self):
        self.assertEqual(run(b'',_kernel_test=True),dict(landlock=True,seccomp=True,no_new_privs=True,positive_read=True))
    def test_no_candidate_in_probe(self):
        with self.assertRaises(ValueError): run(b'candidate',_kernel_test=True)
