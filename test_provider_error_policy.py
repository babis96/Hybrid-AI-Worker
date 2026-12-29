import io
import json
import sqlite3
import tempfile
import time
import unittest
import urllib.error
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import multi_models as mm
from certify_models import certify, classify_smoke
from unified_budget import open_budget


def model(name="vendor/first:free"):
    return dict(provider="openrouter", model=name, group="account", mode="zero_price",
                enabled=True, zero_cost_confirmed=True, verified_at=int(time.time()) - 1,
                expires_at=int(time.time()) + 3600, units_per_call=1, max_input_bytes=65536,
                max_output_tokens=4096, limits=dict(requests_minute=10, requests_day=20,
                tokens_minute=250000, tokens_day=5000000, units_day=20))


def error(code, message, body_code=None, headers=None):
    body = json.dumps({"error": {"code": code if body_code is None else body_code,
                                 "message": message}}).encode()
    return urllib.error.HTTPError("https://example.invalid", code, "", headers or {}, io.BytesIO(body))


class ProviderErrorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.budget = open_budget(self.p)

    def rows(self, sql):
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            return db.execute(sql).fetchall()

    def test_explicit_missing_model_isolated(self):
        m = model()
        status = mm.handle_http_failure(self.budget, m, error(404, "No endpoints found for vendor/first:free."))
        self.assertEqual(status, "http_model_404")
        self.assertEqual(self.rows("SELECT * FROM cooldowns"), [])
        self.assertFalse(self.budget.reserve(m, "first", 10, shared=True))
        self.assertTrue(self.budget.reserve(model("vendor/second:free"), "second", 10, shared=True))
        self.budget.record(m, "event", status, 1)
        self.assertEqual(self.rows("SELECT status FROM model_events"), [("http_model_404",)])

    def test_auth_and_rate_limits_remain_provider_wide(self):
        for code in (401, 402, 403, 429):
            with self.subTest(code=code):
                mock = type("Budget", (), {})()
                calls = []
                mock.outcome = lambda *a: calls.append(("outcome", a))
                mock.cool = lambda *a: calls.append(("cool", a))
                status = mm.handle_http_failure(mock, model(), error(code, "No endpoints found for vendor/first:free.",
                                                          headers={"Retry-After": "180"}))
                self.assertEqual(status, "http_" + str(code))
                self.assertEqual(calls[-1], ("cool", ("openrouter", 180 if code == 429 else 86400)))

    def test_unknown_or_mismatched_errors_are_not_isolated(self):
        for message, code_in_body in (("No endpoints found for another/model:free.", 404),
                                      ("No endpoints found for vendor/first:free-extra.", 404),
                                      ("Invalid request", 404),
                                      ("No endpoints found for vendor/first:free.", 400),
                                      ("x" * 9000, 404)):
            with self.subTest(message=message[:40], code=code_in_body):
                self.assertFalse(mm.model_unavailable(error(404, message, code_in_body), model()["model"]))
        status = mm.handle_http_failure(self.budget, model(), error(404, "Invalid request"))
        self.assertEqual(status, "http_404")
        self.assertEqual(self.rows("SELECT provider FROM cooldowns"), [("openrouter",)])

    def test_400_specific_and_unrelated_provider(self):
        self.assertEqual(mm.handle_http_failure(self.budget, model(),
                         error(400, "Invalid model ID: vendor/first:free")), "http_model_400")
        other = dict(model(), provider="groq")
        self.assertEqual(mm.handle_http_failure(self.budget, other,
                         error(404, "No endpoints found for vendor/first:free.")), "http_404")
        self.assertEqual(self.rows("SELECT provider FROM cooldowns"), [("groq",)])

    def test_generate_tries_another_model_after_explicit_missing_model(self):
        models = [model(), model("vendor/second:free")]
        cfg = {"free_only": True, "billing_disabled_confirmed": True}
        (self.p / "multi-models.json").write_text(json.dumps({"version": 1, "models": models}))
        (self.p / "openrouter.key").write_text("fixture")
        for f in (self.p / "multi-models.json", self.p / "openrouter.key"):
            f.chmod(0o600)
        payload = json.dumps({"files": [{"path": "a.py", "before_sha256": "abc", "source": "x"}]})
        calls = []
        def invoke(m, *_):
            calls.append(m["model"])
            if len(calls) == 1:
                raise error(404, "No endpoints found for " + m["model"] + ".")
            return json.dumps([{"path": "a.py", "before_sha256": "abc", "replacement": "y"}])
        with patch.object(mm, "invoke", side_effect=invoke):
            self.assertIn("replacement", mm.generate(self.p, cfg, "task", payload))
        self.assertEqual(len(set(calls)), 2)
        self.assertEqual(self.rows("SELECT * FROM cooldowns"), [])
        self.assertEqual(sorted(r[0] for r in self.rows("SELECT status FROM model_events")),
                         ["http_model_404", "pass"])

    def test_existing_provider_cooldown_is_never_cleared(self):
        self.budget.cool("openrouter", 86400)
        before = self.rows("SELECT until FROM cooldowns")[0][0]
        self.assertFalse(self.budget.reserve(model(), "blocked", 10, shared=True))
        self.assertEqual(self.rows("SELECT until FROM cooldowns")[0][0], before)

    def test_certification_records_exact_http_status_without_response_body(self):
        m = model()
        cfg = {"free_only": True, "billing_disabled_confirmed": True}
        (self.p / "multi-models.json").write_text(json.dumps({"version": 1, "models": [m]}))
        (self.p / "openrouter.key").write_text("fixture")
        for f in (self.p / "multi-models.json", self.p / "openrouter.key"):
            f.chmod(0o600)
        def transport(*_):
            raise error(404, "No endpoints found for vendor/first:free. secret-marker")
        self.assertEqual(certify(self.p, cfg, [m], 1, transport), [("openrouter", m["model"], "HTTP_MODEL_404")])
        self.assertEqual(self.rows("SELECT status FROM model_events"), [("http_model_404",)])
        self.assertEqual(self.rows("SELECT * FROM cooldowns"), [])

    def test_smoke_classification_without_response_content(self):
        payload = json.dumps({"files": [{"path": "sample.py", "before_sha256": "abc", "source": "VALUE = 1\n"}]})
        def patch_text(value, sha="abc"):
            return json.dumps([dict(path="sample.py", before_sha256=sha, replacement=value)])
        self.assertEqual(classify_smoke("not json", payload), "invalid_json")
        self.assertEqual(classify_smoke(patch_text("VALUE = 2", "wrong"), payload), "invalid_schema")
        self.assertEqual(classify_smoke(patch_text("VALUE = ("), payload), "invalid_python")
        self.assertEqual(classify_smoke(patch_text("VALUE = 3"), payload), "invalid_value")
        self.assertEqual(classify_smoke(patch_text("VALUE = 2\n"), payload), "pass")


if __name__ == "__main__":
    unittest.main()
