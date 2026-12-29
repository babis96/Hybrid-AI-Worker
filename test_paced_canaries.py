import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import unittest
from contextlib import closing

import paced_canaries as scan


class Clock:
    def __init__(self):
        self.elapsed = 0
        self.sleeps = []

    def monotonic(self):
        return self.elapsed

    def sleep(self, duration):
        self.sleeps.append(duration)
        self.elapsed += duration


def model(name="test"):
    return {"provider": "groq", "model": name, "group": "account",
            "max_output_tokens": 1024, "max_input_bytes": 65536, "units_per_call": 1,
            "limits": {"requests_minute": 10, "requests_day": 20,
                       "tokens_minute": 5000, "tokens_day": 100000, "units_day": 20}}


def silent(*args):
    pass


class ScanTests(unittest.TestCase):
    def test_waits_for_minute_limits_and_dispatches_once(self):
        clock = Clock()
        calls = []
        def inspect(m):
            return ["provider_tokens_minute"] if clock.elapsed < 60 else []
        def attempt(m):
            calls.append(m["model"])
            return [(m["provider"], m["model"], "PASS")]
        rows = scan.scan([model()], inspect, attempt, run=True, wait_budget=90, clock=clock, emit=silent)
        self.assertEqual(clock.sleeps, [61])
        self.assertEqual(calls, ["test"])
        self.assertEqual(rows[0][2], "PASS")

    def test_never_waits_for_daily_limits_or_cooldowns(self):
        for reason in ("provider_units_day", "provider_cooldown_800s", "model_cooldown_60s",
                       "request_exceeds_provider_tokens_minute"):
            clock = Clock()
            rows = scan.scan([model()], lambda m: [reason], lambda m: self.fail("dispatched"),
                             run=True, clock=clock, emit=silent)
            self.assertEqual(rows[0][2], "SKIP " + reason)
            self.assertEqual(clock.sleeps, [])

    def test_wait_budget_is_shared_across_candidates(self):
        clock = Clock()
        rows = scan.scan([model("a"), model("b")], lambda m: ["shared_requests_minute"],
                         lambda m: self.fail("dispatched"), run=True, wait_budget=70,
                         clock=clock, emit=silent)
        self.assertEqual(clock.sleeps, [61, 9])
        self.assertTrue(all(r[2].startswith("SKIP") for r in rows))

    def test_dry_run_does_not_dispatch_or_sleep(self):
        clock = Clock()
        rows = scan.scan([model("a"), model("b")],
                         lambda m: [] if m["model"] == "a" else ["provider_tokens_minute"],
                         lambda m: self.fail("dispatched"), clock=clock, emit=silent)
        self.assertEqual([r[2] for r in rows], ["LOCAL_READY", "SKIP provider_tokens_minute"])
        self.assertEqual(clock.sleeps, [])

    def test_race_retries_only_pre_dispatch_skip(self):
        clock = Clock()
        calls = []
        def attempt(m):
            calls.append(1)
            return [(m["provider"], m["model"], scan.QUOTA_SKIP if len(calls) < 3 else "PASS")]
        rows = scan.scan([model()], lambda m: [], attempt, run=True, wait_budget=10,
                         clock=clock, emit=silent)
        self.assertEqual(rows[0][2], "PASS")
        self.assertEqual(clock.sleeps, [2, 2])

    def test_no_retry_after_any_dispatched_result(self):
        for status in ("PASS", "INVALID_JSON", "NETWORK", "HTTP_429", "HTTP_MODEL_404"):
            clock = Clock()
            calls = []
            def attempt(m):
                calls.append(1)
                return [(m["provider"], m["model"], status)]
            rows = scan.scan([model()], lambda m: [], attempt, run=True, clock=clock, emit=silent)
            self.assertEqual(rows[0][2], status)
            self.assertEqual(len(calls), 1)

    def test_race_retries_are_bounded(self):
        clock = Clock()
        calls = []
        def attempt(m):
            calls.append(1)
            return [(m["provider"], m["model"], scan.QUOTA_SKIP)]
        rows = scan.scan([model()], lambda m: [], attempt, run=True, clock=clock, emit=silent)
        self.assertEqual(len(calls), 3)
        self.assertEqual(rows[0][2], scan.QUOTA_SKIP)

    def test_unexpected_result_stops(self):
        with self.assertRaises(ValueError):
            scan.scan([model()], lambda m: [], lambda m: [("other", "test", "PASS")],
                      run=True, emit=silent)

    def test_group_limits_include_other_providers(self):
        m = model()
        state = {"rows": [("gemini", "account", 990, 3000, 1)],
                 "rate": (1, 3000), "used": 0, "count": 1, "groups": {},
                 "cool": {}, "health": {}}
        from diagnose_api_admission import reasons
        actual = scan.admission_reasons(m, state, 1000, 100, reasons)
        self.assertIn("provider_tokens_minute", actual)
        self.assertNotIn("provider_tokens_day", actual)

    def test_oversized_request_is_not_waited_out(self):
        m = model()
        m["limits"]["tokens_minute"] = 100
        state = {"rows": [], "rate": (0, 0), "used": 0, "count": 0,
                 "groups": {}, "cool": {}, "health": {}}
        from diagnose_api_admission import reasons
        actual = scan.admission_reasons(m, state, 1000, 100, reasons)
        self.assertIn("request_exceeds_provider_tokens_minute", actual)
        clock = Clock()
        scan.scan([m], lambda _: actual, lambda _: self.fail("dispatched"),
                  run=True, clock=clock, emit=silent)
        self.assertEqual(clock.sleeps, [])

    def test_bad_limits_rejected(self):
        for budget in (-1, 1801, True):
            with self.assertRaises(ValueError):
                scan.scan([], lambda m: [], lambda m: [], wait_budget=budget, emit=silent)
        with self.assertRaises(ValueError):
            scan.scan([model()] * 21, lambda m: [], lambda m: [], emit=silent)


class RuntimeIntegrationTests(unittest.TestCase):
    def test_real_ledger_and_certifier_without_network(self):
        import certify_models
        import diagnose_api_admission as diagnostic
        from unified_budget import open_budget
        from quota_reconciliation import reconcile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            now = int(time.time())
            models = []
            for name in ("first", "second"):
                m = model(name)
                m.update(mode="free_tier", enabled=True, zero_cost_confirmed=True,
                         verified_at=now - 1, expires_at=now + 3600)
                models.append(m)
            cfg = {"free_only": True, "billing_disabled_confirmed": True}
            (p / "multi-models.json").write_text(json.dumps({"version": 1, "models": models}))
            (p / "groq.key").write_text("fixture")
            for f in (p / "multi-models.json", p / "groq.key"):
                f.chmod(0o600)
            open_budget(p)
            reconcile(p, models)
            calls = []
            def transport(m, key, payload):
                calls.append(m["model"])
                item = json.loads(payload)["files"][0]
                return json.dumps([{"path": item["path"], "before_sha256": item["before_sha256"],
                                    "replacement": "VALUE = 2\n"}])
            def inspect(m):
                now = time.time()
                with closing(sqlite3.connect((p / "ledger.db").as_uri() + "?mode=ro", uri=True)) as db:
                    state = diagnostic.snapshot(db, now)
                return scan.admission_reasons(m, state, now, diagnostic.smoke_payload_size(), diagnostic.reasons)
            def attempt(m):
                return certify_models.certify(p, cfg, [m], 1, transport=transport)
            rows = scan.scan(models, inspect, attempt, run=True, wait_budget=0, emit=silent)
            self.assertEqual(calls, ["first"])
            self.assertEqual(rows[0][2], "PASS")
            self.assertIn("provider_tokens_minute", rows[1][2])
            with closing(sqlite3.connect(p / "ledger.db")) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)

    def test_pinned_runtime_verification(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            def git(*args):
                return subprocess.run(["git", "-C", d, *args], check=True, capture_output=True,
                                      text=True).stdout.strip()
            git("init", "-b", "fixture")
            (p / "file").write_text("one")
            git("add", "file")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "one")
            sha = git("rev-parse", "HEAD")
            scan.verify_runtime(p, sha)
            (p / "file").write_text("two")
            with self.assertRaises(ValueError):
                scan.verify_runtime(p, sha)
            with self.assertRaises(ValueError):
                scan.verify_runtime(p, "0" * 40)


if __name__ == "__main__":
    unittest.main()
