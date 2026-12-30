import unittest

from task_policy import plan


class PlanSuiteContract(unittest.TestCase):
    def task(self, suite):
        return dict(task_id="T", nonce="N", revision=1, objective="Check suite",
                    files=["module.py"], suite=suite)

    def test_unhashable_suite_rejected(self):
        try:
            plan(self.task([]), {"module.py": b"x = 1\n"},
                 {"files": {"module.py"}, "suites": {"unit": {}}})
        except ValueError:
            return
        except TypeError:
            self.fail("invalid suite must raise ValueError")
        self.fail("invalid suite accepted")

    def test_valid_suite_preserved(self):
        result = plan(self.task("unit"), {"module.py": b"x = 1\n"},
                      {"files": {"module.py"}, "suites": {"unit": {}}})
        self.assertEqual(result["suite"], "unit")
