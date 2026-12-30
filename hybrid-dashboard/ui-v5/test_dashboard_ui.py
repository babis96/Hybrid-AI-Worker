"""Offline rendering and HTTP checks. No provider calls."""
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
    models = [{"provider": ("gemini", "groq", "cloudflare", "openrouter")[i % 4],
               "model": f"model-{i:02d}", "ready": "Έτοιμο τοπικά" if i < 6 else "Αναμονή παρόχου",
               "last": ("pass", 1798590000) if i < 3 else None,
               "tasks": 2 if i == 0 else 0, "valid": 3 if i == 0 else 0,
               "failed": 1 if i == 0 else 0, "unknown": 0} for i in range(28)]
    counts = {"requests":1, "known_total":1,
              "tokens":{"input_tokens":123, "output_tokens":97, "total_tokens":220}}
    period = {"total":counts, "models":[{"provider":"gemini", "model":"model-00", **counts}],
              "providers":[{"provider":"gemini", **counts}], "recent":[
                  {"provider":"gemini","model":"model-00","kind":"smoke","total_tokens":220,"started":1798590000}]}
    series = {"unit":"hour", "buckets":[{"start":1798590000,"requests":1,"known":1,"tokens":220}]}
    return {"now":1798591320, "today":8, "models":models, "states":Counter(PASS=3),
            "queue":[], "task_count":3, "attempts":[("HW-SD-001","gemini","model-00",1798590000,"pass","PASS")],
            "usage":{"available":True,"periods":{p:period for p in ui.PERIODS}},
            "series":{p:series for p in ui.PERIODS}}


class RenderTests(unittest.TestCase):
    def test_summary_chart_and_performance_use_data(self):
        page = ui.render_page(fixture(), "Ενεργός")
        for text in ("220", "123", "97", "8 / 450", "Τάση tokens", "Απόδοση μοντέλων",
                     "HW-SD-001", "3 έγκυρες", "6 έτοιμα από 28"):
            self.assertIn(text, page)
        self.assertIn('role="img"', page)
        self.assertIn('class="chart-bar"', page)

    def test_no_usage_has_no_fabricated_chart(self):
        v = fixture()
        v["usage"] = {"available":False,"periods":{}}
        v["series"] = {}
        page = ui.render_page(v, "Ενεργός")
        self.assertIn("Δεν υπάρχουν μετρημένα tokens", page)
        self.assertNotIn('class="chart-bar"', page)
        self.assertIn("Χωρίς διαθέσιμη μέτρηση", page)

    def test_missing_and_zero_are_distinct(self):
        series = {"unit":"hour","buckets":[{"start":1798590000,"requests":1,"known":0,"tokens":None},
                  {"start":1798593600,"requests":1,"known":1,"tokens":0}]}
        chart = ui.chart(series, "24h")
        self.assertIn("Χωρίς σύνολο tokens", chart)
        self.assertIn("0 tokens", chart)

    def test_provider_filter_and_sort(self):
        page = ui.render_content(fixture(), "Ενεργός", "7d", "all", "model", "groq", "tokens")
        self.assertIn('value="groq" selected', page)
        self.assertIn('value="tokens" selected', page)
        self.assertIn("provider=groq", page)
        self.assertIn('data-provider="gemini"', page)
        self.assertIn('data-provider="groq"', page)
        self.assertIn('data-tokens="220"', page)

    def test_escaping_and_query_validation(self):
        page = ui.render_page(fixture(), "<script>bad</script>", search='"><img src=x>')
        self.assertNotIn("<script>bad", page)
        self.assertNotIn("<img src=x>", page)
        self.assertEqual(ui.query_values({"period":["bad"],"filter":["bad"],"provider":["../bad"],
                                         "sort":["oops"],"q":["x"*120]}),
                         ("24h","ready","x"*100,"","ready"))

    def test_warnings_do_not_claim_worker_success(self):
        v = fixture()
        v["states"]["INTERRUPTED"] = 1
        v["today"] = 450
        page = ui.render_page(v, "Σφάλμα")
        self.assertIn("Χρειάζεται προσοχή", page)
        self.assertIn("εξαντληθεί", page)
        self.assertIn("διακοπεί", page)

    def test_local_assets_only(self):
        page = ui.render_page(fixture(), "Ενεργός")
        self.assertNotIn("https://", page)
        self.assertIn('src="/assets/dashboard.js"', page)
        self.assertIn('href="/assets/dashboard.css"', page)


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

    def test_routes_and_security_headers(self):
        for path, mime in (("/", "text/html"), ("/fragment?period=7d", "text/html"),
                           ("/assets/dashboard.css","text/css"), ("/assets/dashboard.js","text/javascript"),
                           ("/healthz","application/json"), ("/api/usage?period=24h","application/json")):
            with self.open(self.base + path) as r:
                self.assertIn(mime, r.headers["Content-Type"])
                self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
                self.assertTrue(r.read())
        with self.open(self.base + "/healthz") as r:
            self.assertEqual(json.load(r)["service"], "hybrid-worker-dashboard-v5")

    def test_foreign_host_and_excess_query_rejected(self):
        for req, code in ((Request(self.base, headers={"Host":"evil.example"}), 403),
                          (self.base + "/?" + "&".join("x=1" for _ in range(20)), 400),
                          (self.base + "/unknown", 404)):
            with self.assertRaises(HTTPError) as err:
                self.open(req)
            self.assertEqual(err.exception.code, code)

    def test_unavailable_data_returns_503(self):
        self.server.RequestHandlerClass = ui.handler_for(lambda: 1/0, self.server.server_port, Path(__file__).parent)
        with self.assertRaises(HTTPError) as err:
            self.open(self.base + "/")
        self.assertEqual(err.exception.code, 503)


if __name__ == "__main__":
    unittest.main()
