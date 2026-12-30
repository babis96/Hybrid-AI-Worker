import unittest

from quality_gate import evaluate


class DigestContract(unittest.TestCase):
    def status(self, receipt):
        return evaluate({}, lambda _: {"status": "PASS"}, lambda _: receipt)["status"]

    def test_malformed_digest_cannot_pass(self):
        for value in (None, False, 0, "", "a" * 63, "a" * 65, "G" * 64, "A" * 64):
            self.assertEqual(self.status({"status": "PASS", "output_sha256": value}), "FAIL")

    def test_valid_digest_passes(self):
        self.assertEqual(self.status({"status": "PASS", "output_sha256": "a" * 64}), "PASS")

    def test_legacy_and_failure_preserved(self):
        self.assertEqual(self.status({"status": "PASS"}), "PASS")
        self.assertEqual(self.status({"status": "FAIL", "output_sha256": "a" * 64}), "FAIL")
