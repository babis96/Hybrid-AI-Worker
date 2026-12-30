import unittest

from task_policy import plan


class PlanPathsContract(unittest.TestCase):
    def task(self, files):
        return dict(task_id="T", nonce="N", revision=1, objective="Check paths",
                    files=files, suite="unit")

    def test_case_alias_rejected(self):
        files = ["module.py", "MODULE.py"]
        inventory = {p: b"x = 1\n" for p in files}
        policy = {"files": set(files), "suites": {"unit": {}}}
        with self.assertRaises(ValueError):
            plan(self.task(files), inventory, policy)

    def test_distinct_paths_preserved(self):
        files = ["module.py", "other.py"]
        inventory = {p: b"x = 1\n" for p in files}
        policy = {"files": set(files), "suites": {"unit": {}}}
        self.assertEqual(list(plan(self.task(files), inventory, policy)["sources"]), files)
