import json
import unittest
from unittest.mock import patch

import real_dispatch as dispatch


class FeedbackTests(unittest.TestCase):
    def edit(self, text, path="subject.mjs"):
        return {"path": path, "before_sha256": "a" * 64, "old": "old", "new": text}

    def exercise(self, edits, results):
        calls = []
        task = {"task_id": "T", "nonce": "N", "revision": 1, "suite": "node-budget",
                "files": ["subject.mjs"], "commit": "a" * 40}
        approval = {"files": ["subject.mjs"]}
        def propose(*args):
            provider = args[4]
            provider("fixture")
            return edits.pop(0)
        def provider(payload, feedback):
            calls.append(feedback)
            return "unused"
        with patch.object(dispatch, "authorize"), patch.object(dispatch, "inventory", return_value={}), \
             patch.object(dispatch, "propose", side_effect=propose), patch.object(dispatch, "dispatch", side_effect=results):
            result = dispatch.execute(task, approval, None, None, provider, None, True)
        return result, calls

    def test_second_attempt_receives_bounded_candidate_and_safe_cases(self):
        first, second = [self.edit("first")], [self.edit("second")]
        failed = {"status": "FAIL", "result": {"exit_code": 1, "failed_assertions": ["private output"],
                  "checks": {"acceptance": {"failed_assertions": [dispatch.SAFE_CASES[0]]}}}}
        passed = {"status": "PASS", "result": {"exit_code": 0}}
        result, calls = self.exercise([first, second], [failed, passed])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(calls[0], [])
        self.assertEqual(calls[1][0]["candidate_edits"], first)
        self.assertEqual(calls[1][0]["failed_cases"], [dispatch.SAFE_CASES[0]])
        self.assertNotIn("private output", json.dumps(calls))
        self.assertNotIn("candidate_edits", json.dumps(result["attempts"]))

    def test_repeated_patch_is_not_dispatched(self):
        edits = [self.edit("first")]
        failed = {"status": "FAIL", "result": {"exit_code": 1}}
        result, calls = self.exercise([edits, edits], [failed])
        self.assertEqual(result["reason"], "repeated patch")
        self.assertEqual(len(result["attempts"]), 1)
        self.assertEqual(len(calls), 2)

    def test_large_candidate_is_not_sent(self):
        edits = [self.edit("x" * (dispatch.MAX_FEEDBACK_BYTES + 1))]
        feedback = dispatch.retry_feedback([{"status": "FAIL"}], edits, "b" * 64)
        self.assertNotIn("candidate_edits", feedback[0])
        self.assertEqual(feedback[0]["patch_sha256"], "b" * 64)

    def test_digest_ignores_operation_order(self):
        a, b = self.edit("a", "a.mjs"), self.edit("b", "b.mjs")
        self.assertEqual(dispatch.patch_digest([a, b]), dispatch.patch_digest([b, a]))

    def test_unknown_failure_names_are_excluded(self):
        self.assertEqual(dispatch.failed_cases({"failed_assertions": ["untrusted"],
            "checks": {"adversarial": {"failed_assertions": [dispatch.SAFE_CASES[-1]]}}}),
            [dispatch.SAFE_CASES[-1]])


if __name__ == "__main__":
    unittest.main()
