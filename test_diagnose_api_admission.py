import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

from diagnose_api_admission import reasons, recent_events, snapshot, smoke_payload_size
from quota_reconciliation import reconcile
from unified_budget import open_budget


class AdmissionDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.budget = open_budget(self.p)
        reconcile(self.p, [])
        self.now = time.time()
        self.m = dict(provider="gemini", model="gemini-test", group="account",
                      max_input_bytes=65536, max_output_tokens=4096, units_per_call=1,
                      limits=dict(requests_minute=5, requests_day=20, tokens_minute=250000,
                                  tokens_day=5000000, units_day=20))

    def read(self):
        with closing(sqlite3.connect((self.p / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return snapshot(db, self.now)

    def why(self, model=None):
        return reasons(model or self.m, self.read(), self.now, smoke_payload_size())

    def test_ready_and_actual_reservation_agree(self):
        bound = 2 * smoke_payload_size() + self.m["max_output_tokens"] + 2048
        self.assertEqual(self.why(), [])
        self.assertTrue(self.budget.reserve(self.m, "fixture", bound, self.now, shared=True))
        self.assertEqual(self.why(), [])

    def test_cooldowns_and_group_mismatch(self):
        self.budget.cool("gemini", 120)
        self.budget.outcome(self.m, False, 120)
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            db.execute("INSERT INTO account_groups VALUES (?,?)", ("gemini", "other"))
            db.commit()
        why = self.why()
        self.assertIn("account_group_mismatch", why)
        self.assertTrue(any(x.startswith("provider_cooldown_") for x in why))
        self.assertTrue(any(x.startswith("model_cooldown_") for x in why))
        self.assertFalse(self.budget.reserve(self.m, "blocked", 100, shared=True))

    def test_provider_and_shared_boundaries(self):
        self.assertTrue(self.budget.reserve(self.m, "first", 200000, self.now, shared=True))
        small = dict(self.m, limits=dict(self.m["limits"], requests_day=1))
        self.assertIn("provider_requests_day", self.why(small))
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            db.execute("INSERT OR REPLACE INTO budget VALUES (date('now'),449)")
            db.commit()
        self.assertIn("shared_requests_day", self.why())
        bound = 2 * smoke_payload_size() + self.m["max_output_tokens"] + 2048
        self.assertFalse(self.budget.reserve(self.m, "second", bound, shared=True))

    def test_token_input_and_minute_limits(self):
        self.assertTrue(self.budget.reserve(self.m, "first", 249999, self.now, shared=True))
        small = dict(self.m, max_input_bytes=1,
                     limits=dict(self.m["limits"], requests_minute=1, tokens_minute=250000))
        why = self.why(small)
        for reason in ("input_limit", "provider_requests_minute", "provider_tokens_minute",
                       "shared_tokens_minute"):
            self.assertIn(reason, why)

    def test_read_only_snapshot_preserves_database(self):
        db = self.p / "ledger.db"
        before = hashlib.sha256(db.read_bytes()).digest()
        self.read()
        self.assertEqual(hashlib.sha256(db.read_bytes()).digest(), before)

    def test_unmigrated_ledger_has_no_verdict(self):
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            db.execute("DELETE FROM worker_migrations")
            db.commit()
        with self.assertRaisesRegex(ValueError, "migration"):
            self.read()

    def test_recent_events_are_bounded_and_do_not_return_tickets(self):
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            for i in range(7):
                db.execute("INSERT INTO model_events VALUES (?,?,?,?,?,?)",
                           ("private-ticket-" + str(i), "openrouter", "model", "http_auth", 20, self.now + i))
            db.execute("INSERT INTO model_events VALUES (?,?,?,?,?,?)",
                       ("other-private-ticket", "cloudflare", "model", "invalid", 5, self.now))
            db.commit()
        with closing(sqlite3.connect((self.p / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True)) as db:
            events = recent_events(db)
        self.assertEqual(len(events), 6)
        self.assertEqual(events[0][0:3], ("openrouter", "model", "http_auth"))
        self.assertNotIn("private-ticket", repr(events))
        self.assertEqual(events[-1][0:3], ("cloudflare", "model", "invalid"))

    def test_events_only_does_not_require_credentials_or_runtime(self):
        home = self.p / "home"
        config = home / ".config/hybrid-worker"
        config.mkdir(parents=True)
        open_budget(config)
        reconcile(config, [])
        run = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("diagnose_api_admission.py")),
                              "--events-only"], env=dict(os.environ, HOME=str(home)),
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        self.assertIn("No recorded events", run.stdout)
        self.assertIn("No inference sent", run.stdout)

    def test_cli_uses_local_snapshot_without_exposing_credentials(self):
        import multi_models
        home = self.p / "home"
        config = home / ".config/hybrid-worker"
        config.mkdir(parents=True)
        now = int(time.time())
        model = dict(self.m, model="gemini-3.1-flash-lite", mode="free_tier",
                     enabled=True, zero_cost_confirmed=True, verified_at=now - 1,
                     expires_at=now + 3600)
        files = {
            "service-config.json": json.dumps({"free_only": True, "billing_disabled_confirmed": True}),
            "multi-models.json": json.dumps({"version": 1, "models": [model]}),
            "gemini.key": "secret-fixture-do-not-print",
        }
        for name, value in files.items():
            path = config / name
            path.write_text(value)
            path.chmod(0o600)
        open_budget(config)
        reconcile(config, [])
        db = config / "ledger.db"
        before = hashlib.sha256(db.read_bytes()).digest()
        run = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("diagnose_api_admission.py")),
                              "--runtime", str(Path(multi_models.__file__).parent)],
                             env=dict(os.environ, HOME=str(home)), capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        self.assertIn("gemini gemini-3.1-flash-lite LOCAL_READY", run.stdout)
        self.assertNotIn("secret-fixture-do-not-print", run.stdout + run.stderr)
        self.assertEqual(hashlib.sha256(db.read_bytes()).digest(), before)


if __name__ == "__main__":
    unittest.main()
