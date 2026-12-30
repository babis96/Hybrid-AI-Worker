"""Offline tests for provider token receipts and the dashboard."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import usage_meter as meter
import multi_models as models
sys.path.insert(0, str(Path(__file__).parent / "hybrid-dashboard"))
import worker_dashboard as dashboard


def gemini(u):
    return {"usageMetadata": u, "candidates": [{"finishReason": "STOP",
            "content": {"parts": [{"text": "[]"}]}}]}


def compatible(u):
    return {"usage": u, "choices": [{"finish_reason": "stop", "message": {"content": "[]"}}]}


def model(provider):
    return {"provider": provider, "model": "vendor/test:free" if provider == "kilo" else "test-model",
            "max_output_tokens": 10, "account_id": "abc", "kilo_no_paid_routes_confirmed": True}


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ledger.db"
        sqlite3.connect(self.path).close()

    def rows(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute("SELECT * FROM usage_receipts ORDER BY started")]

    def test_gemini_exact_total_and_subsets(self):
        u = dict(promptTokenCount=100, candidatesTokenCount=20, totalTokenCount=137,
                 cachedContentTokenCount=40, thoughtsTokenCount=12, toolUsePromptTokenCount=5)
        with meter.measure(self.path, "a", "gemini", "g", "HW-1"):
            self.assertEqual(models.invoke(model("gemini"), "secret", "private",
                                           lambda *args: gemini(u)), "[]")
        r = self.rows()[0]
        self.assertEqual([r[k] for k in ("input_tokens", "output_tokens", "total_tokens",
                                         "cached_tokens", "reasoning_tokens", "tool_input_tokens")],
                         [100, 20, 137, 40, 12, 5])
        self.assertEqual((r["state"], r["total_basis"], r["task_id"]), ("reported", "provider", "HW-1"))
        self.assertNotIn("secret", json.dumps(r))
        self.assertNotIn("private", json.dumps(r))

    def test_openai_compatible_providers(self):
        u = {"prompt_tokens": 7, "completion_tokens": 4, "total_tokens": 11,
             "prompt_tokens_details": {"cached_tokens": 3},
             "completion_tokens_details": {"reasoning_tokens": 2}}
        for provider in ("groq", "openrouter", "nvidia", "kilo"):
            with meter.measure(self.path, provider, provider, "m"):
                models.invoke(model(provider), "key", "x", lambda *args: compatible(u))
        for r in self.rows():
            self.assertEqual((r["total_tokens"], r["cached_tokens"], r["reasoning_tokens"]), (11, 3, 2))

    def test_cloudflare_nested_and_cohere_billed(self):
        cf = {"success": True, "result": {"response": "[]", "usage": {
            "prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}}
        with meter.measure(self.path, "cf", "cloudflare", "m"):
            models.invoke(model("cloudflare"), "key", "x", lambda *args: cf)
        co = {"finish_reason": "COMPLETE", "message": {"content": [{"type": "text", "text": "[]"}]},
              "usage": {"tokens": {"input_tokens": 9, "output_tokens": 4},
                        "billed_units": {"input_tokens": 6, "output_tokens": 3}}}
        with meter.measure(self.path, "co", "cohere", "m"):
            models.invoke(model("cohere"), "key", "x", lambda *args: co)
        a, b = self.rows()
        self.assertEqual((a["total_tokens"], a["total_basis"]), (7, "provider"))
        self.assertEqual((b["total_tokens"], b["total_basis"], b["billed_input_tokens"],
                          b["billed_output_tokens"]), (13, "sum_components", 6, 3))

    def test_ollama_local_counts(self):
        data = {"done": True, "done_reason": "stop", "message": {"content": "[]"},
                "prompt_eval_count": 8, "eval_count": 3}
        with patch.object(models, "local_digest", return_value="digest"), patch.object(models, "local_json", return_value=data):
            with meter.measure(self.path, "o", "ollama", "m"):
                models.invoke(dict(model("ollama"), digest="digest"), "", "x")
        r = self.rows()[0]
        self.assertEqual((r["total_tokens"], r["total_basis"]), (11, "sum_components"))

    def test_missing_partial_invalid_and_failed_response(self):
        with meter.measure(self.path, "missing", "gemini", "m"):
            meter.observe(gemini({}))
        with meter.measure(self.path, "partial", "gemini", "m"):
            meter.observe(gemini({"promptTokenCount": 0, "totalTokenCount": "123",
                                  "candidatesTokenCount": True, "thoughtsTokenCount": -1}))
        with self.assertRaises(TimeoutError):
            with meter.measure(self.path, "timeout", "gemini", "m"):
                raise TimeoutError()
        with self.assertRaises(ValueError):
            with meter.measure(self.path, "invalid", "gemini", "m"):
                models.invoke(model("gemini"), "", "", lambda *args: {
                    "usageMetadata": {"totalTokenCount": 17}, "candidates": []})
        a, b, c, d = self.rows()
        self.assertEqual((a["state"], a["total_tokens"]), ("missing", None))
        self.assertEqual((b["state"], b["input_tokens"], b["output_tokens"]), ("partial", 0, None))
        self.assertEqual(c["state"], "no_response")
        self.assertEqual((d["state"], d["total_tokens"]), ("partial", 17))

    def test_duplicates_do_not_overwrite_and_contexts_isolate(self):
        def run(i):
            with meter.measure(self.path, str(i), "groq", "m", "HW-" + str(i)):
                meter.observe(compatible({"prompt_tokens": i, "completion_tokens": 1, "total_tokens": i+1}))
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(run, range(20)))
        with meter.measure(self.path, "1", "groq", "m"):
            meter.observe(compatible({"total_tokens": 999}))
        rows = self.rows()
        self.assertEqual(len(rows), 20)
        self.assertEqual(sum(r["total_tokens"] for r in rows), 210)

    def test_missing_ledger_does_not_create_file_or_block_dispatch(self):
        absent = self.path.parent / "absent.db"
        with meter.measure(absent, "a", "gemini", "m"):
            result = models.invoke(model("gemini"), "", "", lambda *args: gemini({"totalTokenCount": 3}))
        self.assertEqual(result, "[]")
        self.assertFalse(absent.exists())

    def test_summary_windows_and_nulls(self):
        now = time.time()
        for key, ts, total in (("a", now-10, 10), ("b", now-90000, 20), ("c", now-100, None)):
            with patch.object(meter.time, "time", return_value=ts):
                with meter.measure(self.path, key, "groq", "m", "HW-1"):
                    meter.observe(compatible({"total_tokens": total}))
        with closing(sqlite3.connect(self.path)) as db:
            view = dashboard.usage_summary(db, now)
        day, week = view["periods"]["24h"], view["periods"]["7d"]
        self.assertEqual((day["total"]["requests"], day["total"]["known_total"],
                          day["total"]["tokens"]["total_tokens"]), (2, 1, 10))
        self.assertIsNone(day["total"]["tokens"]["input_tokens"])
        self.assertEqual(week["total"]["tokens"]["total_tokens"], 30)
        self.assertEqual(week["tasks"][0]["task"], "HW-1")
        self.assertEqual(day["states"]["partial"], 1)

    def test_old_ledger_and_bad_counters(self):
        with closing(sqlite3.connect(self.path)) as db:
            self.assertFalse(dashboard.usage_summary(db, time.time())["available"])
        for bad in (True, "9", -1, float("nan"), 10**13, {}, None):
            self.assertIsNone(meter.count(bad))
        self.assertEqual(meter.count(0), 0)
        self.assertEqual(meter.count(4.0), 4)


if __name__ == "__main__":
    unittest.main()
