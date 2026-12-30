import unittest

from task_policy import plan


class SourceNulContract(unittest.TestCase):
    def plan(self, source):
        task = {"task_id": "T", "nonce": "N", "revision": 1, "objective": "Validate source",
                "files": ["module.py"], "suite": "unit"}
        return plan(task, {"module.py": source}, {"files": {"module.py"}, "suites": {"unit": {}}})

    def test_nul_source_rejected(self):
        with self.assertRaises(ValueError):
            self.plan(b"x = 1\x00\n")

    def test_valid_utf8_source_preserved(self):
        self.assertIn("module.py", self.plan("x = 'α'\n".encode())["sources"])
