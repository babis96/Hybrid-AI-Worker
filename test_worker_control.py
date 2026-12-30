import concurrent.futures
import json
from pathlib import Path
import tempfile
import unittest

from self_queue import SelfQueue
import worker_control as ctl


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "queue.db"
        self.q = SelfQueue(self.path, self_parallelism=2)
        self.models = {ctl.FIXED, ("groq", "test")}
        self.catalog = {"HW-SD-001": {}}
        self.n = 0

    def tearDown(self):
        self.tmp.cleanup()

    def request(self, action, target=None, value=None, revision=None, rid=None):
        self.n += 1
        return dict(request_id=rid or f"{self.n:032x}",
                    revision=ctl.snapshot(self.path)["revision"] if revision is None else revision,
                    action=action, target=target, value=value)

    def apply(self, request):
        return ctl.apply(self.path, request, self.models, self.catalog, 2, True, retry_guard=lambda *_: True)

    def add(self, id, self_task=False, deps=()):
        payload = dict(lane="free-api", repository="test/repo", files=[id + ".py"])
        if self_task: payload["self_task"] = id
        self.q.add_task(id, payload, deps=deps)

    def test_pause_resume_and_limit_atomically(self):
        self.add("A", True); self.add("B", True)
        self.apply(self.request("dispatch.pause"))
        self.assertIsNone(self.q.claim_lane("free-api"))
        self.apply(self.request("dispatch.resume"))
        self.apply(self.request("self.pause"))
        self.assertIsNone(self.q.claim_lane("free-api"))
        self.apply(self.request("self.resume"))
        self.apply(self.request("limit.set", value=1))
        first = self.q.claim_lane("free-api")
        self.assertIsNotNone(first)
        self.assertIsNone(self.q.claim_lane("free-api"))
        self.apply(self.request("limit.set", value=2))
        self.assertIsNotNone(self.q.claim_lane("free-api"))
        with self.assertRaises(ctl.ControlError):
            self.apply(self.request("limit.set", value=3))

    def test_fixed_model_and_priority_dependencies(self):
        self.add("A"); self.add("B", deps=("A",)); self.add("C")
        self.apply(self.request("task.priority", "C", 100))
        self.apply(self.request("model.disable", list(ctl.FIXED)))
        self.assertIsNone(self.q.claim_lane("free-api"))
        self.apply(self.request("model.enable", list(ctl.FIXED)))
        self.assertEqual(self.q.claim_lane("free-api")[0], "C")
        self.assertIsNone(self.q.claim_lane("free-api"))
        with self.assertRaises(ctl.ModelDisabled):
            self.apply(self.request("model.disable", list(ctl.FIXED)))
            ctl.require_model(self.path, *ctl.FIXED)

    def test_cancel_restore_retry_and_archive(self):
        self.add("HW-SD-001", True)
        self.apply(self.request("task.cancel", "HW-SD-001"))
        self.assertIsNone(self.q.claim_lane("free-api"))
        self.apply(self.request("task.restore", "HW-SD-001"))
        id, _, token = self.q.claim_lane("free-api")
        with self.assertRaises(ctl.ControlError):
            self.apply(self.request("task.cancel", id))
        self.q.finish(id, token, {"status":"FAIL", "reason":"test"})
        self.apply(self.request("task.retry", id))
        self.assertGreater(self.q.self_attempt(id), 0)
        with ctl.connect(self.path, "ro") as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM operator_retry_history").fetchone()[0], 1)
        self.assertEqual(self.q.claim_lane("free-api")[0], id)

    def test_no_retry_after_commit_or_interruption(self):
        self.add("HW-SD-001", True)
        id, _, token = self.q.claim_lane("free-api")
        self.q.finish(id, token, {"status":"FAIL", "commit":"abc"})
        with self.assertRaises(ctl.ControlError):
            self.apply(self.request("task.retry", id))
        self.q.quarantine(id)
        with ctl.connect(self.path, "rw") as db:
            db.execute("UPDATE backlog SET state='INTERRUPTED' WHERE id=?", (id,))
        with self.assertRaises(ctl.ControlError):
            self.apply(self.request("task.retry", id))

    def test_replay_conflict_and_atomic_concurrency(self):
        req = self.request("dispatch.pause")
        result = self.apply(req)
        self.assertTrue(self.apply(req)["replayed"])
        self.assertEqual(result["revision"], 1)
        with self.assertRaises(ctl.ControlError) as err:
            self.apply(dict(req, action="dispatch.resume"))
        self.assertEqual(err.exception.status, 409)
        requests = [self.request("dispatch.resume", revision=1) for _ in range(8)]
        def attempt(r):
            try: self.apply(r); return True
            except ctl.ControlError: return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt, requests)), 1)
        self.assertEqual(ctl.snapshot(self.path)["revision"], 2)

    def test_catalog_allowlist_withdraw_and_settle(self):
        with self.assertRaises(ctl.ControlError):
            self.apply(self.request("catalog.request", "HW-SD-999"))
        self.apply(self.request("catalog.request", "HW-SD-001"))
        self.assertEqual(ctl.pending_requests(self.path), ["HW-SD-001"])
        self.apply(self.request("catalog.withdraw", "HW-SD-001"))
        self.assertEqual(ctl.pending_requests(self.path), [])
        self.apply(self.request("catalog.request", "HW-SD-001"))
        self.add("HW-SD-001", True)
        ctl.settle_requests(self.path, self.catalog)
        self.assertEqual(ctl.snapshot(self.path)["requests"]["HW-SD-001"], "QUEUED")

    def test_invalid_shapes_and_unapproved_models(self):
        for req in (self.request("model.enable", ["unknown", "x"]),
                    self.request("task.priority", "A", True),
                    dict(self.request("dispatch.pause"), action=[]),
                    dict(self.request("dispatch.pause"), extra=True)):
            with self.assertRaises(ctl.ControlError):
                self.apply(req)
        self.assertEqual(ctl.snapshot(self.path)["revision"], 0)

    def test_reject_unapproved_model_without_exposing_credentials(self):
        self.apply(self.request("model.disable", ["groq", "test"]))
        self.assertFalse(ctl.allowed(self.path, "groq", "test"))
        self.assertTrue(ctl.allowed(self.path, *ctl.FIXED))
        self.assertNotIn("payload", json.dumps(ctl.snapshot(self.path)))

    def test_provider_pause_preserves_individual_exclusions(self):
        self.apply(self.request("model.disable", ["groq", "test"]))
        self.apply(self.request("provider.disable", "gemini"))
        self.assertFalse(ctl.allowed(self.path, *ctl.FIXED))
        self.apply(self.request("provider.enable", "gemini"))
        self.assertTrue(ctl.allowed(self.path, *ctl.FIXED))
        self.assertFalse(ctl.allowed(self.path, "groq", "test"))
        with self.assertRaises(ctl.ControlError):
            self.apply(self.request("provider.disable", "unapproved"))

    def test_self_pause_keeps_other_work_and_dependencies(self):
        self.add("S", True); self.add("A"); self.add("B", deps=("A",))
        self.apply(self.request("self.pause"))
        id, _, token = self.q.claim_lane("free-api")
        self.assertEqual(id, "A")
        self.q.finish(id, token, {"status":"FAIL"})
        self.assertIsNone(self.q.claim_lane("free-api"))
        self.apply(self.request("self.resume"))
        self.assertEqual(self.q.claim_lane("free-api")[0], "S")
