import unittest
from quality_gate import evaluate


class GateEvidenceContract(unittest.TestCase):
    def test_rejects_contradictory_pass(self):
        for evidence in ({"status": "PASS", "exit_code": 1},
                         {"status": "PASS", "executed": 0},
                         {"status": "PASS", "failed_assertions": ["case"]},
                         {"status": "PASS", "error_tests": ["case"]}):
            result = evaluate({}, lambda _: evidence, lambda _: {"status": "PASS"})
            self.assertEqual(result["status"], "FAIL")

    def test_consistent_pass(self):
        evidence = {"status": "PASS", "exit_code": 0, "executed": 3, "failed_assertions": []}
        self.assertEqual(evaluate({}, lambda _: evidence, lambda _: evidence)["status"], "PASS")

    def test_failure_remains_failure(self):
        self.assertEqual(evaluate({}, lambda _: {"status": "FAIL"},
                                  lambda _: {"status": "PASS"})["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
