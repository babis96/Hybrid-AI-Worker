import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from self_queue import SelfQueue


class SelfQueueTests(unittest.TestCase):
    def test_quota_deferral_survives_restart_and_requires_current_token(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "queue.db"
            q = SelfQueue(path)
            row = {"lane": "free-api", "repository": "example/repo", "files": ["a.py"]}
            q.add_task("HW-SD-001", row)
            task, _, token = q.claim_lane("free-api")
            with patch("self_queue.time.time", return_value=1000):
                self.assertFalse(q.finish(task, "wrong", {"status": "DEFERRED", "reason": "capacity"}))
                self.assertTrue(q.finish(task, token, {"status": "DEFERRED", "reason": "capacity"}))
            q = SelfQueue(path)
            self.assertEqual(q.self_attempt(task), 1)
            with patch("self_queue.time.time", return_value=1899):
                self.assertIsNone(q.claim_lane("free-api"))
            with patch("self_queue.time.time", return_value=1900):
                self.assertEqual(q.claim_lane("free-api")[0], task)

    def test_other_work_can_run_while_self_task_waits(self):
        with tempfile.TemporaryDirectory() as d:
            q = SelfQueue(Path(d) / "queue.db")
            row = {"lane": "free-api", "repository": "example/repo", "files": ["a.py"]}
            q.add_task("HW-SD-001", row, priority=10)
            q.add_task("OTHER-001", dict(row, files=["b.py"]))
            task, _, token = q.claim_lane("free-api")
            q.finish(task, token, {"status": "DEFERRED", "reason": "provider"})
            self.assertEqual(q.claim_lane("free-api")[0], "OTHER-001")


if __name__ == "__main__":
    unittest.main()
