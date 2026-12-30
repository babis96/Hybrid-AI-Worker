import unittest

from quality_gate import evaluate


class SkippedEvidenceContract(unittest.TestCase):
    def test_skipped_or_todo_cannot_pass(self):
        for field in ("skipped", "skipped_tests", "todo", "cancelled"):
            evidence = {"status": "PASS", field: ["case"]}
            result = evaluate({}, lambda _: evidence, lambda _: {"status": "PASS"})
            if result["status"] != "FAIL":
                self.fail("incomplete evidence accepted: " + field)

    def test_legacy_and_complete_evidence_pass(self):
        result = evaluate({}, lambda _: {"status": "PASS"},
                          lambda _: {"status": "PASS", "skipped": 0, "todo": [], "cancelled": 0})
        self.assertEqual(result["status"], "PASS")
