"""Offline tests for the local dashboard UI. No provider requests."""
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

import dashboard_ui as ui


def fixture():
    models = []
    for i in range(28):
        provider = ("gemini", "groq", "cloudflare", "openrouter")[i % 4]
        ready = i < 6
        models.append({"provider": provider, "model": f"model-{i:02d}",
                       "ready": "Έτοιμο τοπικά" if ready else "Αναμονή παρόχου",
                       "last": ("pass", 1798590000) if i < 3 else None,
                       "usage": int(i < 2), "tasks": 0, "valid": 0, "failed": 0,
                       "unknown": 0, "task_pass": 0, "task_fail": 0})
    counts = {"requests": 1, "known_total": 1, "tokens": {"input_tokens": 123,
              "output_tokens": 97, "total_tokens": 220}}
    period = {"total": counts, "models": [{"provider": "gemini", "model": "model-00", **counts}],
              "providers": [{"provider": "gemini", **counts}],
              "tasks": [], "daily": [{"day": "2026-12-30", **counts}],
              "recent": [{"provider": "gemini", "model": "model-00", "kind": "smoke",
                          "total_tokens": 220, "started": 1798590000}]}
    return {"now": 1798591320, "today": 8, "total": 111, "requests24": 29, "tokens24": 248222,
            "usage": {"available": True, "periods": {p: period for p in ui.PERIODS}},
            "models": models, "states": Counter(PASS=3), "queue": [], "task_count": 3,
            "attempts": [("HW-SD-001", "gemini", "model-00", 1798590000, "pass", "PASS")]}


class RenderTests(unittest.TestCase):
    def test_summary_separates_measured_from_reserved(self):
        page = ui.render_page(fixture(), "Ενεργός")
        self.assertIn("220", page)
        self.assertIn("123", page)
        self.assertIn("97", page)
        self.assertIn("8 / 450", page)
        self.assertNotIn("248.222", page)
        self.assertIn("1/1 αιτήματα με σύνολο", page)

    def test_default_shows_ready_and_filter_handles_all(self):
        ready = ui.render_content(fixture(), "Ενεργός")
        all_models = ui.render_content(fixture(), "Ενεργός", filt="all")
        self.assertEqual(ready.count('data-ready="0"'), 22)
        self.assertEqual(ready.count(' hidden>'), 23)  # 22 rows and empty-state message
        self.assertNotIn('data-ready="0" data-search="cloudflare model-06 Αναμονή παρόχου" hidden>', all_models)

    def test_search_is_accent_insensitive_and_escaped(self):
        page = ui.render_content(fixture(), "Ενεργός", filt="all", search='"><script>alert(1)</script>')
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertEqual(ui.normalized("Έτοιμο"), ui.normalized("ετοιμο"))

    def test_unknown_usage_is_not_zero(self):
        view = fixture()
        view["usage"] = {"available": False, "periods": {}}
        page = ui.render_content(view, "Ενεργός")
        self.assertIn("Αναμονή μετρήσεων", page)
        self.assertIn('class="metric-value">—', page)

    def test_warnings_for_interrupted_and_inactive(self):
        view = fixture()
        view["states"]["INTERRUPTED"] = 2
        view["today"] = 450
        page = ui.render_content(view, "Σφάλμα")
        self.assertIn("Χρειάζεται προσοχή", page)
        self.assertIn("2 εργασίες", page)
        self.assertIn("εξαντληθεί", page)

    def test_queue_and_task_attribution(self):
        view = fixture()
        view["models"][0].update(tasks=2, valid=3, failed=1, unknown=0)
        view["states"].update(PENDING=1, RUNNING=1)
        view["queue"] = [("HW-SD-002", "PENDING"), ("HW-SD-003", "RUNNING")]
        page = ui.render_content(view, "Ενεργός")
        self.assertIn("HW-SD-002", page)
        self.assertIn("Η κατάσταση αφορά ολόκληρη την εργασία", page)
        self.assertIn("Πρόσφατες προσπάθειες", page)
        self.assertIn("Απόδοση ανά μοντέλο", page)
        self.assertIn("Μη έγκυρες", page)

    def test_query_defaults_and_limit(self):
        self.assertEqual(ui.query_values({"period": ["oops"], "filter": ["bad"], "q": ["x"*200]}),
                         ("24h", "ready", "x"*100))

    def test_period_links_preserve_filter(self):
        page = ui.render_content(fixture(), "Ενεργός", "7d", "all", "gemini")
        self.assertIn("period=30d&amp;filter=all&amp;q=gemini", page)
        self.assertIn('id="period-7d" data-period="7d" class="period selected"', page)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        self.server.RequestHandlerClass = ui.handler_for(lambda: (fixture(), "Ενεργός"),
                                                          self.server.server_port, Path(__file__).parent)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.open = build_opener(ProxyHandler({})).open

    def test_page_assets_fragment_and_health(self):
        for path, mime in (("/", "text/html"), ("/fragment?period=7d", "text/html"),
                           ("/assets/dashboard.css", "text/css"), ("/assets/dashboard.js", "text/javascript"),
                           ("/healthz", "application/json"), ("/api/usage?period=24h", "application/json")):
            with self.open(self.base + path) as r:
                self.assertIn(mime, r.headers["Content-Type"])
                self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
                self.assertTrue(r.read())

    def test_reject_foreign_host_and_excess_query(self):
        for req, code in ((Request(self.base, headers={"Host": "evil.example"}), 403),
                          (self.base + "/?" + "&".join("x=1" for _ in range(20)), 400)):
            with self.assertRaises(HTTPError) as err:
                self.open(req)
            self.assertEqual(err.exception.code, code)

    def test_api_stays_read_only(self):
        with self.open(self.base + "/api/usage?period=7d") as r:
            self.assertEqual(json.load(r)["total"]["tokens"]["total_tokens"], 220)
        with self.assertRaises(HTTPError) as err:
            self.open(self.base + "/unknown")
        self.assertEqual(err.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
