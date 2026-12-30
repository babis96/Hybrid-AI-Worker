"""Offline checks for read-only receipt aggregation and chart scales."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest

import dashboard_data as data

UTC = timezone.utc
NOW = datetime(2026, 12, 30, 12, 34, tzinfo=UTC).timestamp()


class SeriesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def database(self, rows=()):
        with sqlite3.connect(self.root / "ledger.db") as db:
            db.execute("CREATE TABLE usage_receipts(started REAL, total_tokens INTEGER)")
            db.execute("CREATE INDEX receipts_started ON usage_receipts(started)")
            db.executemany("INSERT INTO usage_receipts VALUES(?,?)", rows)

    def test_missing_table_and_empty_receipts(self):
        with sqlite3.connect(self.root / "ledger.db") as db:
            db.execute("CREATE TABLE other(x)")
        self.assertEqual(data.read_series(self.root, NOW)["24h"]["buckets"], [])
        (self.root / "ledger.db").unlink()
        self.database()
        self.assertEqual(data.read_series(self.root, NOW)["all"]["buckets"], [])

    def test_missing_database_is_never_created(self):
        with self.assertRaises(FileNotFoundError):
            data.read_series(self.root, NOW)
        self.assertFalse((self.root / "ledger.db").exists())

    def test_rolling_bounds_and_unknown_totals(self):
        self.database([(NOW-86401, 700), (NOW-86400, 20), (NOW-60, 200),
                       (NOW-30, None), (NOW-10, 0), (NOW+1, 900)])
        before = (self.root / "ledger.db").read_bytes()
        series = data.read_series(self.root, NOW)
        hourly = series["24h"]["buckets"]
        self.assertEqual(series["24h"]["unit"], "hour")
        self.assertEqual(len(hourly), 25)
        self.assertEqual(sum(b["requests"] for b in hourly), 4)
        self.assertEqual(sum(b["known"] for b in hourly), 3)
        self.assertEqual(sum(b["tokens"] or 0 for b in hourly), 220)
        self.assertEqual(sum(b["tokens"] or 0 for b in series["all"]["buckets"]), 920)
        self.assertEqual(before, (self.root / "ledger.db").read_bytes())

    def test_unknown_and_zero_remain_distinct(self):
        self.database([(NOW-7200, None), (NOW-60, 0)])
        buckets = data.read_series(self.root, NOW)["24h"]["buckets"]
        self.assertTrue(any(b["requests"] and b["known"] == 0 and b["tokens"] is None for b in buckets))
        self.assertTrue(any(b["known"] == 1 and b["tokens"] == 0 for b in buckets))
        self.assertTrue(any(b["requests"] == 0 and b["tokens"] is None for b in buckets))

    def test_calendar_buckets_cross_year_and_month(self):
        old = datetime(2023, 11, 12, tzinfo=UTC).timestamp()
        self.database([(old, 5), (NOW-86400*30, 8), (NOW-1, 10)])
        s = data.read_series(self.root, NOW)
        self.assertEqual(s["all"]["unit"], "year")
        self.assertEqual(sum(b["tokens"] or 0 for b in s["all"]["buckets"]), 23)
        self.assertEqual(s["7d"]["unit"], "day")
        self.assertEqual(len(s["30d"]["buckets"]), 31)

    def test_recent_all_uses_months(self):
        self.database([(datetime(2026, 11, 3, tzinfo=UTC).timestamp(), 7), (NOW, 11)])
        series = data.read_series(self.root, NOW)["all"]
        self.assertEqual(series["unit"], "month")
        self.assertEqual([b["tokens"] for b in series["buckets"]], [7, 11])

    def test_future_only_is_empty(self):
        self.database([(NOW+1, 10)])
        self.assertEqual(data.read_series(self.root, NOW)["24h"]["buckets"], [])

    def test_readable_axis_scales(self):
        for value in (0, 1, 3, 9, 220, 1000, 999999, 10**12):
            with self.subTest(value=value):
                top, step = data.axis_max(value)
                self.assertGreaterEqual(top, value)
                self.assertGreater(step, 0)
                self.assertEqual(top % step, 0)
                self.assertLessEqual(top // step, 5)

    def test_provider_readiness_is_not_a_pass(self):
        models = [{"provider":"gemini","model":"a","ready":"Έτοιμο τοπικά","last":("network", 20)},
                  {"provider":"gemini","model":"b","ready":"Ημερήσιο όριο","last":("pass", 10)},
                  {"provider":"groq","model":"c","ready":"Έτοιμο τοπικά","last":None}]
        selected = {"providers":[{"provider":"groq","requests":2,"known_total":1,
                                  "tokens":{"total_tokens":25}},
                                 {"provider":"old","requests":1,"known_total":0,"tokens":{"total_tokens":None}}]}
        rows = {r["provider"]:r for r in data.provider_overview(models, selected)}
        self.assertEqual(rows["gemini"]["ready"], 1)
        self.assertEqual(rows["gemini"]["last"], ("network", 20))
        self.assertEqual(rows["old"]["models"], 0)
        self.assertIsNone(rows["old"]["tokens"])


if __name__ == "__main__":
    unittest.main()
