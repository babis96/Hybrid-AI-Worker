import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError, URLError

from backlog import Backlog
from worker_diagnostics import exception_code, result_code, self_summary
import worker_control as control


class DiagnosticsTests(unittest.TestCase):
    def test_errors_never_expose_messages(self):
        secret = "private-token-do-not-display"
        self.assertEqual(exception_code(HTTPError(secret, 429, secret, {}, None)), "rate_limit")
        self.assertEqual(exception_code(HTTPError(secret, 403, secret, {}, None)), "authentication")
        self.assertEqual(exception_code(RuntimeError("gemini http error: 429")), "rate_limit")
        self.assertEqual(exception_code(URLError(secret)), "network")
        self.assertEqual(exception_code(FileNotFoundError(secret)), "runtime")
        self.assertEqual(result_code(json.dumps({"reason": secret})), "unknown")
        self.assertEqual(result_code({"candidate": {"status": "FAIL"}}), "candidate_tests")
        self.assertEqual(result_code("broken"), "unknown")

    def test_interruption_receipt_and_dotted_ids(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "queue.db"
            queue = Backlog(path)
            control.initialize(path)
            queue.add("task.1", {"lane": "free-api"})
            _, _, _ = queue.claim()
            self.assertTrue(queue.quarantine("task.1", "network"))
            task = control.snapshot(path)["tasks"][0]
            self.assertEqual((task["id"], task["state"], task["failure"]),
                             ("task.1", "INTERRUPTED", "network"))
            with self.assertRaises(ValueError):
                queue.quarantine("task.1", "secret")

    def test_legacy_and_failed_results_remain_distinct(self):
        self.assertEqual(result_code(None), "unknown")
        self.assertEqual(result_code({"reason": "candidate tests failed"}), "candidate_tests")
        self.assertEqual(result_code({"reason": "expected baseline failure not demonstrated"}), "baseline")

    def test_catalog_states(self):
        state = dict(self_enabled=True, catalog_available=True, dispatch_paused=False,
                     self_paused=False, tasks=[dict(id="A", self_task=True, state="PASS")],
                     catalog={"A": {"depends": []}})
        self.assertEqual(self_summary(state)["status"], "catalog_exhausted")
        state["catalog"]["B"] = {"depends": ["A"]}
        self.assertEqual(self_summary(state)["status"], "ready")
        state["tasks"][0]["state"] = "FAIL"
        self.assertEqual(self_summary(state)["status"], "dependencies_blocked")
        state["tasks"][0]["state"] = "INTERRUPTED"
        self.assertEqual(self_summary(state)["status"], "needs_recovery")
        state["tasks"][0].update(state="FAIL", recovery_required=True)
        self.assertEqual(self_summary(state)["status"], "needs_recovery")
        state["self_paused"] = True
        self.assertEqual(self_summary(state)["status"], "paused")


if __name__ == "__main__":
    unittest.main()
