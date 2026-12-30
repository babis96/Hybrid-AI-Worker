from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from backlog import Backlog
import worker_control as control


class ControlInsightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "queue.db"
        self.queue = Backlog(self.path)
        control.initialize(self.path)
        self.queue.add("A", {"self_task": "A", "lane": "free-api"})
        self.queue.add("B", {"self_task": "B", "lane": "free-api"}, deps=("A",))
        with closing(self.queue.connect()) as db:
            db.execute("UPDATE backlog SET state='FAIL',result=? WHERE id='A'",
                       ('{"status":"FAIL","commit":"unreconciled"}',))

    def tearDown(self):
        self.temp.cleanup()

    def test_snapshot_and_retry_agree_on_unreconciled_commit(self):
        snapshot = control.snapshot(self.path)
        tasks = {t["id"]: t for t in snapshot["tasks"]}
        self.assertEqual(tasks["A"]["retry_state"], "reconcile")
        self.assertTrue(tasks["A"]["recovery_required"])
        self.assertEqual(tasks["B"]["block_reason"], "dependency_failed")
        self.assertEqual(snapshot["insights"]["reconcile"], 1)
        request = dict(request_id="a" * 32, revision=snapshot["revision"],
                       action="task.retry", target="A", value=None)
        with self.assertRaises(control.ControlError):
            control.apply(self.path, request, set(), {}, retry_guard=lambda *_: True)
        self.assertEqual(control.snapshot(self.path)["revision"], snapshot["revision"])

    def test_retry_checks_live_ref_even_when_snapshot_allows_request(self):
        with closing(self.queue.connect()) as db:
            db.execute("UPDATE backlog SET result=? WHERE id='A'", ('{"status":"FAIL"}',))
        snapshot = control.snapshot(self.path)
        self.assertEqual(snapshot["tasks"][0]["retry_state"], "check_ref")
        request = dict(request_id="b" * 32, revision=snapshot["revision"],
                       action="task.retry", target="A", value=None)
        with self.assertRaises(control.ControlError):
            control.apply(self.path, request, set(), {}, retry_guard=lambda *_: False)


if __name__ == "__main__":
    unittest.main()
