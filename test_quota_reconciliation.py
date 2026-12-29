import concurrent.futures
import json
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

from quota_reconciliation import day, reconcile
from shared_budget import reserve

NOW = 1798550000.0
MODELS = [{"provider": "gemini", "group": "account", "units_per_call": 1},
          {"provider": "groq", "group": "groq-account", "units_per_call": 1}]


def execute(path, sql, args=()):
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(sql, args).fetchall()
        db.commit()
        return rows


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.db = self.p / "ledger.db"
        reconcile(self.p, [], NOW)

    def test_existing_provider_reservation_is_counted_globally(self):
        execute(self.db, "INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
                ("modern", "gemini", "account", "model", NOW - 10, 500, 1))
        reconcile(self.p, MODELS, NOW)
        self.assertEqual(execute(self.db, "SELECT day FROM ai22 WHERE identity='modern'"), [(day(NOW),)])
        self.assertEqual(execute(self.db, "SELECT tokens FROM api_rate WHERE identity='modern'"), [(500,)])

    def test_legacy_gemini_and_provider_reservation_are_imported_once(self):
        execute(self.db, "INSERT INTO ai22 VALUES (?,?)", ("HW-SD-005::gemini::0", day(NOW)))
        execute(self.db, "INSERT INTO api_rate VALUES (?,?,?)", ("HW-SD-005::gemini::0", NOW - 30, 900))
        legacy = self.p / "provider-quota.db"
        execute(legacy, "CREATE TABLE free_reservations (provider TEXT,identity TEXT,units INTEGER,created REAL)")
        execute(legacy, "INSERT INTO free_reservations VALUES (?,?,?,?)",
                ("groq", "HW-SD-006::groq::0", 1, NOW - 20))
        for _ in range(3):
            reconcile(self.p, MODELS, NOW)
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM reservations"), [(2,)])
        self.assertEqual(execute(self.db, "SELECT tokens FROM reservations WHERE provider='gemini'"), [(900,)])
        self.assertEqual(execute(self.db, "SELECT tokens FROM reservations WHERE provider='groq'"), [(250000,)])
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM ai22"), [(2,)])

    def test_unknown_is_charged_once_globally_and_to_each_provider(self):
        execute(self.db, "INSERT INTO ai22 VALUES (?,?)", ("unknown", day(NOW)))
        for _ in range(3):
            reconcile(self.p, MODELS, NOW)
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM reservations"), [(2,)])
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM ai22"), [(1,)])
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM api_rate"), [(1,)])
        self.assertEqual(execute(self.db, "SELECT DISTINCT tokens FROM reservations"), [(250000,)])
        extra = {"provider": "openrouter", "group": "router", "units_per_call": 1}
        reconcile(self.p, MODELS + [extra], NOW)
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM reservations"), [(3,)])
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM ai22"), [(1,)])

    def test_conflicting_history_rolls_back(self):
        execute(self.db, "INSERT INTO ai22 VALUES (?,?)", ("HW-SD-005::gemini::0", day(NOW)))
        execute(self.db, "INSERT INTO account_groups VALUES (?,?)", ("gemini", "different"))
        with self.assertRaisesRegex(ValueError, "group changed"):
            reconcile(self.p, MODELS, NOW)
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM reservations"), [(0,)])

    def test_concurrent_reconciliation_is_idempotent(self):
        execute(self.db, "INSERT INTO ai22 VALUES (?,?)", ("HW-SD-001::gemini::0", day(NOW)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(lambda _: reconcile(self.p, MODELS, NOW), range(12)))
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM reservations"), [(1,)])
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM ai22"), [(1,)])

    def test_missing_group_and_legacy_aggregate_fail_closed(self):
        execute(self.db, "INSERT INTO ai22 VALUES (?,?)", ("HW-SD-002::gemini::0", day(NOW)))
        with self.assertRaisesRegex(ValueError, "account"):
            reconcile(self.p, [MODELS[1]], NOW)
        execute(self.db, "INSERT INTO budget VALUES (?,?)", (day(NOW), 2))
        with self.assertRaisesRegex(ValueError, "aggregate"):
            reconcile(self.p, MODELS, NOW)

    def test_disabled_multi_does_not_invent_attribution(self):
        execute(self.db, "INSERT INTO ai22 VALUES (?,?)", ("unknown", day(NOW)))
        reconcile(self.p, [], NOW)
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM reservations"), [(0,)])

    def test_legacy_gemini_reserves_same_account_as_multi(self):
        now = int(time.time())
        cfg = self.p / "service-config.json"
        cfg.write_text(json.dumps({"free_only": True, "billing_disabled_confirmed": True}))
        key = self.p / "gemini.key"
        key.write_text("fixture")
        model = {"provider": "gemini", "model": "gemini-3.1-flash-lite",
                 "group": "account", "mode": "free_tier", "enabled": True,
                 "zero_cost_confirmed": True, "verified_at": now - 1, "expires_at": now + 3600,
                 "limits": {"requests_minute": 1, "requests_day": 10, "tokens_minute": 250000,
                            "tokens_day": 5000000, "units_day": 10},
                 "max_input_bytes": 65536, "max_output_tokens": 4096, "units_per_call": 1}
        registry = self.p / "multi-models.json"
        registry.write_text(json.dumps({"version": 1, "models": [model]}))
        for f in (cfg, key, registry):
            f.chmod(0o600)
        self.assertTrue(reserve(self.db, "legacy-task", token_bound=100))
        self.assertFalse(reserve(self.db, "another-task", token_bound=100))
        from multi_models import Budget
        self.assertFalse(Budget(self.db).reserve(model, "multi-task", 100, shared=True))
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM ai22"), [(1,)])
        self.assertEqual(execute(self.db, "SELECT provider,model FROM reservations"),
                         [("gemini", "gemini-3.1-flash-lite")])

    def test_missing_legacy_gemini_attestation_denies_request(self):
        cfg = self.p / "service-config.json"
        cfg.write_text(json.dumps({"free_only": True, "billing_disabled_confirmed": True}))
        cfg.chmod(0o600)
        registry = self.p / "multi-models.json"
        registry.write_text(json.dumps({"version": 1, "models": []}))
        registry.chmod(0o600)
        self.assertFalse(reserve(self.db, "legacy-task", token_bound=100))
        self.assertEqual(execute(self.db, "SELECT COUNT(*) FROM ai22"), [(0,)])


if __name__ == "__main__":
    unittest.main()
