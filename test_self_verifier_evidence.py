"""Offline contract tests for the pinned self-development verifier."""
import hashlib
import unittest

from self_verifier import verify_candidate


def receipt(**overrides):
    result = {"status": "PASS", "exit_code": 0, "executed": 2,
              "failed_tests": [], "error_tests": [],
              "output_sha256": hashlib.sha256(b"synthetic output").hexdigest(),
              "evidence_trust": "process-reported"}
    result.update(overrides)
    return result


class SelfVerifierEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.inventory = {"target.py": b"VALUE = 1\n", "test_self_target.py": b"pass\n"}
        self.changes = {"target.py": b"VALUE = 2\n"}
        self.suite = {"modules": ["test_self_target"], "expected": 2}

    def verify(self, evidence):
        return verify_candidate(self.inventory, self.suite, self.changes,
                                ["target.py"], lambda *_: evidence)

    def test_complete_receipt_passes_and_reruns(self):
        calls = []
        def run(*args):
            calls.append(args)
            return receipt()
        result = verify_candidate(self.inventory, self.suite, self.changes, ["target.py"], run)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(result["changes_sha256"]), 64)

    def test_contradictory_evidence_fails(self):
        cases = [{"exit_code": 1}, {"exit_code": False}, {"executed": 0},
                 {"executed": True}, {"executed": 3}, {"status": "FAIL"},
                 {"failed_tests": ["test_bad"]}, {"error_tests": ["test_bad"]},
                 {"failed_tests": None}, {"output_sha256": "bad"},
                 {"evidence_trust": "model-reported"}, {"skipped": 1},
                 {"skipped_tests": ["test_skipped"]}, {"todo": 1}, {"cancelled": 1}]
        for change in cases:
            with self.subTest(change=change):
                self.assertEqual(self.verify(receipt(**change))["status"], "FAIL")

    def test_missing_fields_and_non_dict_fail(self):
        for key in receipt():
            evidence = receipt()
            del evidence[key]
            with self.subTest(key=key):
                self.assertEqual(self.verify(evidence)["status"], "FAIL")
        self.assertEqual(self.verify(None)["status"], "FAIL")

    def test_scope_and_path_are_independently_checked(self):
        for changes, allowed in (({"test_self_target.py": b"pass\n"}, ["target.py"]),
                                 ({"../target.py": b"pass"}, ["../target.py"]),
                                 ({"target.py": b"pass"}, ["../target.py"]),
                                 ({"missing.py": b"pass"}, ["missing.py"])):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    verify_candidate(self.inventory, self.suite, changes, allowed, lambda *_: receipt())

    def test_invalid_content_never_runs(self):
        def never(*_):
            self.fail("runner invoked for invalid content")
        for data in (b"VALUE = 1\n", b"\x00", b"x" * 65537, "not bytes"):
            with self.subTest(length=len(data)):
                with self.assertRaises(ValueError):
                    verify_candidate(self.inventory, self.suite, {"target.py": data}, ["target.py"], never)
        with self.assertRaises(SyntaxError):
            verify_candidate(self.inventory, self.suite, {"target.py": b"def ("}, ["target.py"], never)

    def test_invalid_expected_count(self):
        for value in (0, -1, True, "2", None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    verify_candidate(self.inventory, dict(self.suite, expected=value),
                                     self.changes, ["target.py"], lambda *_: receipt())


if __name__ == "__main__":
    unittest.main()
