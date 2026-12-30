import json
import unittest

from worker_insights import annotate_queue, retry_state


class RetryTests(unittest.TestCase):
    def test_only_failed_self_tasks_can_be_checked(self):
        payload = {"self_task": "A"}
        self.assertEqual(retry_state("A", "FAIL", payload, '{"status":"FAIL"}', 0), "check_ref")
        for state, data in [("PASS", payload), ("FAIL", {}), ("FAIL", {"self_task": "B"})]:
            self.assertEqual(retry_state("A", state, data, '{"status":"FAIL"}', 0), "unavailable")

    def test_incomplete_or_promoted_receipts_require_reconciliation(self):
        for receipt in (None, "{", [], {"status": "PASS"}, {"status": "FAIL", "commit": "abc"}):
            self.assertEqual(retry_state("A", "FAIL", {"self_task": "A"}, receipt, 0), "reconcile")
        self.assertEqual(retry_state("A", "FAIL", {"self_task": "A"}, {"status": "FAIL"}, True), "reconcile")

    def test_retry_limit_is_not_a_git_check(self):
        args = ("A", "FAIL", {"self_task": "A"}, {"status": "FAIL"})
        self.assertEqual(retry_state(*args, 2), "check_ref")
        self.assertEqual(retry_state(*args, 3), "exhausted")


class QueueTests(unittest.TestCase):
    def test_dependencies_and_failure_counts(self):
        tasks = [
            {"id": "A", "state": "PASS"},
            {"id": "B", "state": "FAIL", "retry_state": "reconcile"},
            {"id": "C", "state": "RUNNING"},
            {"id": "D", "state": "INTERRUPTED"},
            {"id": "E", "state": "PENDING", "dependencies": ["A"]},
            {"id": "F", "state": "PENDING", "dependencies": ["B"]},
            {"id": "G", "state": "PENDING", "dependencies": ["C"]},
            {"id": "H", "state": "PENDING", "dependencies": ["missing"]},
        ]
        state = annotate_queue({"tasks": tasks}, ("gemini", "fixed"))
        self.assertEqual(state["insights"], dict(pending=4, unblocked=1, blocked=3,
            running=1, failed=1, interrupted=1, reconcile=2, retry_check=0))
        self.assertEqual([t.get("block_reason") for t in tasks[4:]],
                         [None, "dependency_failed", "dependency_waiting", "dependency_missing"])

    def test_controls_take_precedence(self):
        tasks = [{"id": "A", "state": "PENDING", "self_task": True},
                 {"id": "B", "state": "PENDING", "lane": "free-api"}]
        state = {"tasks": tasks, "self_paused": True, "disabled_providers": ["gemini"]}
        annotate_queue(state, ("gemini", "fixed"))
        self.assertEqual([t["block_reason"] for t in tasks], ["self_paused", "model_disabled"])
        state["dispatch_paused"] = True
        annotate_queue(state, ("gemini", "fixed"))
        self.assertEqual([t["block_reason"] for t in tasks], ["dispatch_paused", "dispatch_paused"])


if __name__ == "__main__":
    unittest.main()
