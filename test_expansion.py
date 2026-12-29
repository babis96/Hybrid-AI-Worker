import concurrent.futures
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import certify_models
import cloudflare_policy
import multi_models as mm
import self_development as sd
from self_promotion import parallelism, promote, resolve_parent
from self_queue import SelfQueue
from self_verifier import verify_candidate
from test_multi_models import model
from unified_budget import open_budget, health_path


class ExpansionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p = Path(self.temp.name)
        self.cfg = dict(free_only=True, billing_disabled_confirmed=True)

    def registry(self, models):
        f = self.p / "multi-models.json"
        f.write_text(json.dumps(dict(version=1, models=models)))
        f.chmod(0o600)
        for provider in {m["provider"] for m in models}:
            key = self.p / (provider + ".key")
            key.write_text("test-key")
            key.chmod(0o600)

    def test_cloudflare_allowlist_and_minimum(self):
        m = model("cloudflare", "@cf/openai/gpt-oss-20b")
        m.update(max_input_bytes=2400, max_output_tokens=1024)
        units = cloudflare_policy.required_units(m["model"], 2400, 1024)
        m["limits"]["units_day"] = 8000
        with self.assertRaises(ValueError):
            mm.validate(dict(version=1, models=[dict(m, units_per_call=units-1)]))
        self.assertEqual(len(mm.validate(dict(version=1, models=[dict(m, units_per_call=units)]))), 1)
        self.assertFalse(mm.valid_model("cloudflare", "@cf/unknown/model"))
        for paid in mm.CF_PAID:
            self.assertFalse(mm.valid_model("cloudflare", paid))
        for name, rates in cloudflare_policy.RATES.items():
            self.assertTrue(mm.valid_model("cloudflare", name))
            self.assertGreater(min(rates), 0)
            self.assertGreaterEqual(cloudflare_policy.required_units(name, 2048, 1024),
                                    cloudflare_policy.required_units(name, 1024, 512))

    def test_legacy_cloudflare_is_quarantined_without_rewriting(self):
        good = model()
        bad = model("cloudflare", "@cf/unknown/model")
        under = model("cloudflare", "@cf/openai/gpt-oss-20b")
        self.registry([good, bad, under])
        before = (self.p / "multi-models.json").read_bytes()
        self.assertEqual(mm.load(self.p, self.cfg), [good])
        _, rejected = mm.review_cloudflare(json.loads(before))
        self.assertEqual({reason for _, reason in rejected}, {"unreviewed model", "unit reservation too small"})
        self.assertEqual(before, (self.p / "multi-models.json").read_bytes())

    def test_migration_preserves_history_and_is_idempotent(self):
        m = model()
        old = mm.Budget(self.p / "multi-model-quota.db")
        self.assertTrue(old.reserve(m, "old", 3))
        old.outcome(m, False, 120)
        old.cool("groq", 120)
        b = open_budget(self.p)
        self.assertEqual(health_path(self.p), self.p / "ledger.db")
        self.assertEqual(b.scores()[("gemini", "gemini-test")], (0, 1))
        open_budget(self.p)
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT provider FROM cooldowns").fetchone()[0], "groq")
        with closing(sqlite3.connect(self.p / "multi-model-quota.db")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)

    def test_migration_failure_rolls_back(self):
        with closing(sqlite3.connect(self.p / "multi-model-quota.db")) as db:
            db.execute("CREATE TABLE reservations(identity TEXT)")
            db.commit()
        with self.assertRaises(sqlite3.Error):
            open_budget(self.p)
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 0)
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='worker_migrations'").fetchone())

    def test_atomic_shared_cap_across_threads(self):
        b = open_budget(self.p)
        m = model()
        m["limits"].update(requests_minute=100, requests_day=100)
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            db.execute("CREATE TABLE ai22(identity TEXT PRIMARY KEY,day TEXT NOT NULL)")
            db.executemany("INSERT INTO ai22 VALUES (?,date('now'))", [(str(i),) for i in range(448)])
            db.commit()
        def reserve(i):
            return b.reserve(m, "new:" + str(i), 5, shared=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            self.assertEqual(sum(pool.map(reserve, range(24))), 2)
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai22").fetchone()[0], 450)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM api_rate").fetchone()[0], 2)

    def test_quota_denial_has_no_partial_provider_reservation(self):
        b = open_budget(self.p)
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            db.execute("CREATE TABLE budget(day TEXT PRIMARY KEY,used INTEGER NOT NULL)")
            db.execute("INSERT INTO budget VALUES (date('now'),450)")
            db.commit()
        self.assertFalse(b.reserve(model(), "denied", 5, shared=True))
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM account_groups").fetchone()[0], 0)

    def test_certification_is_explicit_scoped_and_accounted(self):
        m = model()
        self.registry([m])
        def transport(_m, _key, payload):
            item = json.loads(payload)["files"][0]
            return json.dumps([dict(path=item["path"], before_sha256=item["before_sha256"],
                                    replacement="VALUE = 2\n")])
        self.assertEqual(certify_models.certify(self.p, self.cfg, [m], 1, transport)[0][2], "PASS")
        with self.assertRaises(ValueError):
            certify_models.certify(self.p, dict(free_only=False), [m], 1, transport)
        with self.assertRaises(ValueError):
            certify_models.certify(self.p, self.cfg, [m], 21, transport)
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT status FROM model_events").fetchone()[0], "pass")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai22").fetchone()[0], 1)

    def test_health_routing_and_event_evidence(self):
        a, b = model(), model("groq", "test-model")
        self.registry([a, b])
        budget = open_budget(self.p)
        budget.outcome(a, False, 60)
        payload = json.dumps(dict(files=[dict(path="a.py", before_sha256="hash", source="x")]))
        result = json.dumps([dict(path="a.py", before_sha256="hash", replacement="y")])
        with patch.object(mm, "invoke", return_value=result) as invoke:
            self.assertEqual(mm.generate(self.p, self.cfg, "task", payload), result)
            self.assertEqual(invoke.call_args.args[0]["provider"], "groq")
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT provider,status FROM model_events").fetchall(), [("groq", "pass")])

    def test_parallel_claim_is_bounded_and_conflicts_are_blocked(self):
        q = SelfQueue(self.p / "queue.db", self_parallelism=2)
        def row(path, self_task):
            return dict(lane="free-api", repository="repo", files=[path], self_task=self_task)
        q.add_task("HW-SD-006", row("a.py", "HW-SD-006"), priority=5)
        q.add_task("HW-SD-007", row("b.py", "HW-SD-007"), priority=4)
        q.add_task("HW-SD-008", row("A.py", "HW-SD-008"), priority=3)
        q.add_task("OTHER", dict(lane="free-api", repository="repo", files=["c.py"]))
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            claims = [x for x in pool.map(lambda _: q.claim_lane("free-api"), range(8)) if x]
        self.assertEqual({x[0] for x in claims}, {"HW-SD-006", "HW-SD-007"})
        q.quarantine("HW-SD-006")
        for task, _, token in claims:
            if task == "HW-SD-007":
                q.finish(task, token, dict(status="PASS"))
        self.assertIsNone(q.claim_lane("free-api"))

    def test_regular_tasks_remain_serial(self):
        q = SelfQueue(self.p / "queue.db", self_parallelism=2)
        for id, path in (("A", "a.py"), ("B", "b.py")):
            q.add_task(id, dict(lane="free-api", repository="repo", files=[path]))
        self.assertIsNotNone(q.claim_lane("free-api"))
        self.assertIsNone(q.claim_lane("free-api"))
        for value in (0, 3, True, "2"):
            with self.assertRaises(ValueError):
                parallelism(value)

    def test_admission_fills_only_independent_reviewed_slots(self):
        q = SelfQueue(self.p / "queue.db", self_parallelism=2)
        q.add_task("HW-SD-005", dict(lane="free-api", repository=sd.REPOSITORY,
                                     files=["old.py"], self_task="HW-SD-005"))
        task, _, token = q.claim_lane("free-api")
        base = "a" * 40
        q.finish(task, token, dict(status="PASS", commit=base))
        specs = [
            dict(id="HW-SD-005", file="old.py", test="test_self_old.py", depends=[]),
            dict(id="HW-SD-006", file="shared_budget.py", test="test_self_rate_identity.py", depends=[task]),
            dict(id="HW-SD-007", file="task_policy.py", test="test_self_patch_shape.py", depends=[task]),
            dict(id="HW-SD-008", file="shared_budget.py", test="test_self_other.py", depends=[task]),
        ]
        # This fixture tests queue concurrency independently of design bindings.
        cfg = dict(self_development_enabled=True, self_development_root=str(self.p),
                   self_development_base=base, self_parallelism=2, self_design_enabled=False)
        with patch.object(sd, "eligible", return_value=["gemini"]), \
                patch.object(sd, "ref_head", return_value=base), \
                patch.object(sd, "sync_catalog", return_value="b" * 40), \
                patch.object(sd, "catalog", return_value=specs):
            sd.admit(q, self.p, cfg)
        claims = [q.claim_lane("free-api"), q.claim_lane("free-api")]
        self.assertEqual({x[0] for x in claims}, {"HW-SD-006", "HW-SD-007"})
        self.assertIsNone(q.claim_lane("free-api"))

    def test_concurrent_git_promotions_and_conflict(self):
        sd.git(self.p, "init", "-b", "fixture")
        for file in ("shared_budget.py", "task_policy.py"):
            (self.p / file).write_text("VALUE = 1\n")
        sd.git(self.p, "add", ".")
        sd.git(self.p, "commit", "-m", "fixture")
        base = sd.git(self.p, "rev-parse", "HEAD").stdout.decode().strip()
        barrier = threading.Barrier(2)
        def work(args):
            name, task, test = args
            barrier.wait(timeout=10)
            return promote(self.p, base, base, {name: b"VALUE = 2\n"}, task, {}, [name, test])[0]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            commits = list(pool.map(work, [("shared_budget.py", "HW-SD-006", "test_self_rate_identity.py"),
                                           ("task_policy.py", "HW-SD-007", "test_self_patch_shape.py")]))
        head = sd.ref_head(self.p, base)
        self.assertIn(head, commits)
        files = sd.read_files(self.p, head, ["shared_budget.py", "task_policy.py"])
        self.assertEqual(set(files.values()), {b"VALUE = 2\n"})
        self.assertEqual(sd.git(self.p, "rev-parse", "HEAD").stdout.decode().strip(), base)
        with self.assertRaisesRegex(ValueError, "scope changed"):
            resolve_parent(self.p, base, base, ["shared_budget.py"])

    def test_verifier_rejects_false_pass_and_out_of_scope_changes(self):
        inv = {"a.py": b"VALUE = 1\n"}
        suite = dict(modules=["test"], expected=2)
        fake = lambda *_: dict(status="PASS", exit_code=0, executed=1)
        self.assertEqual(verify_candidate(inv, suite, {"a.py": b"VALUE = 2\n"}, ["a.py"], fake)["status"], "FAIL")
        with self.assertRaises(ValueError):
            verify_candidate(inv, suite, {"b.py": b"x=1"}, ["a.py"], fake)
        with self.assertRaises(SyntaxError):
            verify_candidate(inv, suite, {"a.py": b"def ("}, ["a.py"], fake)


if __name__ == "__main__":
    unittest.main()
