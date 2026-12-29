"""Regression tests for conservative reconciliation of historical quota rows."""
import datetime
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from quota_reconciliation import reconcile

NOW = 1798550000.0
MODELS = [{"provider": "gemini", "group": "account", "units_per_call": 1}]


def utc_day(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date().isoformat()


def sql(path, statement, params=()):
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(statement, params).fetchall()
        db.commit()
        return rows


class HistoryIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ledger = self.root / "ledger.db"
        reconcile(self.root, [], NOW)

    def test_conflicting_day_and_timestamp_stop_import(self):
        sql(self.ledger, "INSERT INTO ai22 VALUES (?,?)", ("unknown", utc_day(NOW - 86400)))
        sql(self.ledger, "INSERT INTO api_rate VALUES (?,?,?)", ("unknown", NOW - 5, 100))
        with self.assertRaises(ValueError):
            reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM reservations"), [(0,)])

    def test_invalid_legacy_units_stop_and_preserve_source(self):
        legacy = self.root / "provider-quota.db"
        sql(legacy, "CREATE TABLE free_reservations (provider TEXT, identity TEXT, units INTEGER, created REAL)")
        sql(legacy, "INSERT INTO free_reservations VALUES (?,?,?,?)", ("gemini", "legacy", -2, NOW - 5))
        with self.assertRaises(ValueError):
            reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM reservations"), [(0,)])
        self.assertEqual(sql(legacy, "SELECT units FROM free_reservations"), [(-2,)])

    def test_invalid_existing_provider_units_stop(self):
        sql(self.ledger, "INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
            ("modern", "gemini", "account", "model", NOW - 5, 100, -1))
        with self.assertRaises(ValueError):
            reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM ai22"), [(0,)])

    def test_unparseable_token_count_is_charged_conservatively(self):
        sql(self.ledger, "INSERT INTO ai22 VALUES (?,?)", ("unknown", utc_day(NOW)))
        sql(self.ledger, "INSERT INTO api_rate VALUES (?,?,?)", ("unknown", NOW - 5, "invalid"))
        reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT tokens,typeof(tokens) FROM api_rate WHERE identity=?",
                             ("unknown",)), [(250000, "integer")])

    def test_missing_timestamp_moves_older_day_forward_conservatively(self):
        sql(self.ledger, "INSERT INTO ai22 VALUES (?,?)", ("unknown", utc_day(NOW - 86400)))
        reconcile(self.root, MODELS, NOW)
        reconcile(self.root, MODELS, NOW + 1)
        self.assertEqual(sql(self.ledger, "SELECT day FROM ai22 WHERE identity=?", ("unknown",)), [(utc_day(NOW),)])
        self.assertEqual(sql(self.ledger, "SELECT ts,tokens FROM api_rate WHERE identity=?", ("unknown",)),
                         [(NOW, 250000)])
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM reservations"), [(1,)])

    def test_future_timestamp_across_utc_midnight_stops_import(self):
        before_midnight = datetime.datetime(2026, 12, 29, 23, 59, 50,
                                            tzinfo=datetime.timezone.utc).timestamp()
        legacy = self.root / "provider-quota.db"
        sql(legacy, "CREATE TABLE free_reservations (provider TEXT, identity TEXT, units INTEGER, created REAL)")
        sql(legacy, "INSERT INTO free_reservations VALUES (?,?,?,?)",
            ("gemini", "future", 1, before_midnight + 20))
        with self.assertRaises(ValueError):
            reconcile(self.root, MODELS, before_midnight)
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM reservations"), [(0,)])

    def test_reused_provider_identity_with_different_timestamp_stops(self):
        sql(self.ledger, "INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
            ("duplicate", "gemini", "account", "model", NOW - 120, 100, 1))
        legacy = self.root / "provider-quota.db"
        sql(legacy, "CREATE TABLE free_reservations (provider TEXT, identity TEXT, units INTEGER, created REAL)")
        sql(legacy, "INSERT INTO free_reservations VALUES (?,?,?,?)",
            ("gemini", "duplicate", 1, NOW - 5))
        with self.assertRaises(ValueError):
            reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT created FROM reservations"), [(NOW - 120,)])
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM ai22"), [(0,)])

    def test_late_failure_rolls_back_earlier_imports(self):
        legacy = self.root / "provider-quota.db"
        sql(legacy, "CREATE TABLE free_reservations (provider TEXT, identity TEXT, units INTEGER, created REAL)")
        sql(legacy, "INSERT INTO free_reservations VALUES (?,?,?,?)",
            ("gemini", "valid", 1, NOW - 10))
        sql(legacy, "INSERT INTO free_reservations VALUES (?,?,?,?)",
            ("gemini", "invalid", -1, NOW - 5))
        with self.assertRaises(ValueError):
            reconcile(self.root, MODELS, NOW)
        for table in ("reservations", "ai22", "api_rate", "account_groups"):
            self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM " + table), [(0,)])
        self.assertEqual(sql(legacy, "SELECT COUNT(*) FROM free_reservations"), [(2,)])

    def test_same_provider_record_can_be_replayed(self):
        legacy = self.root / "provider-quota.db"
        sql(legacy, "CREATE TABLE free_reservations (provider TEXT, identity TEXT, units INTEGER, created REAL)")
        sql(legacy, "INSERT INTO free_reservations VALUES (?,?,?,?)",
            ("gemini", "legacy", 2, NOW - 5))
        for _ in range(3):
            reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT identity,created,units FROM reservations"),
                         [("legacy", NOW - 5, 2)])
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM ai22"), [(1,)])

    def test_current_shared_identity_cannot_hide_older_provider_reservation(self):
        sql(self.ledger, "INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
            ("reused", "gemini", "account", "model", NOW - 172800, 100, 1))
        sql(self.ledger, "INSERT INTO ai22 VALUES (?,?)", ("reused", utc_day(NOW)))
        with self.assertRaises(ValueError):
            reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM api_rate"), [(0,)])

    def test_valid_history_is_idempotent(self):
        sql(self.ledger, "INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
            ("modern", "gemini", "account", "model", NOW - 5, 100, 1))
        for _ in range(3):
            reconcile(self.root, MODELS, NOW)
        self.assertEqual(sql(self.ledger, "SELECT COUNT(*) FROM reservations"), [(1,)])
        self.assertEqual(sql(self.ledger, "SELECT day FROM ai22"), [(utc_day(NOW),)])
        self.assertEqual(sql(self.ledger, "SELECT ts,tokens FROM api_rate"), [(NOW - 5, 100)])


if __name__ == "__main__":
    unittest.main()
