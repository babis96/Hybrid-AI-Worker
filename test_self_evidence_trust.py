import unittest

from quality_gate import evaluate


class TrustContract(unittest.TestCase):
    def status(self, receipt):
        return evaluate({}, lambda _: {"status": "PASS"}, lambda _: receipt)["status"]

    def test_unrecognized_trust_cannot_pass(self):
        for value in (None, False, 0, "", "independently-verified", "trusted", []):
            self.assertEqual(self.status({"status": "PASS", "evidence_trust": value}), "FAIL")

    def test_process_reported_passes(self):
        self.assertEqual(self.status({"status": "PASS", "evidence_trust": "process-reported"}), "PASS")

    def test_legacy_and_failure_preserved(self):
        self.assertEqual(self.status({"status": "PASS"}), "PASS")
        self.assertEqual(self.status({"status": "FAIL", "evidence_trust": "process-reported"}), "FAIL")
