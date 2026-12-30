import unittest

from quality_gate import evaluate


class GateRecovery(unittest.TestCase):
    def status(self, evidence):
        return evaluate({}, lambda _: {"status": "PASS"}, lambda _: evidence)["status"]

    def test_legacy(self):
        self.assertEqual(self.status({"status": "PASS"}), "PASS")

    def test_empty_evidence(self):
        self.assertEqual(self.status({"status": "PASS", "exit_code": 0, "executed": 1,
            "skipped": 0, "skipped_tests": [], "todo": [], "cancelled": 0,
            "failed_assertions": [], "failed_tests": [], "error_tests": []}), "PASS")

    def test_incomplete(self):
        for field in ("skipped", "skipped_tests", "todo", "cancelled"):
            self.assertEqual(self.status({"status": "PASS", field: ["case"]}), "FAIL")

    def test_invalid_metadata(self):
        for value in (None, False, "", {}, -1):
            self.assertEqual(self.status({"status": "PASS", "skipped": value}), "FAIL")

    def test_contradictions(self):
        for fields in ({"exit_code": 1}, {"exit_code": False}, {"executed": 0},
                       {"failed_tests": ["case"]}, {"error_tests": ["case"]}):
            self.assertEqual(self.status(dict(fields, status="PASS")), "FAIL")

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            self.status({"status": "unknown"})
        self.assertEqual(self.status({"status": "FAIL"}), "FAIL")
