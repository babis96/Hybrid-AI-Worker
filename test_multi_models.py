import concurrent.futures
import json
import sqlite3
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import configure_multi_models as setup
import multi_models as mm
import provider_dispatch as dispatch


def model(provider="gemini", name="gemini-test"):
    now = int(time.time())
    m = dict(provider=provider, model=name, group=provider + "-default",
             mode=mm.MODES[provider], verified_at=now - 10, expires_at=now + 3600,
             zero_cost_confirmed=True, enabled=True,
             limits=dict(requests_minute=10, requests_day=20, tokens_minute=100000,
                         tokens_day=200000, units_day=20),
             max_output_tokens=4096, max_input_bytes=65536, units_per_call=1)
    if provider == "cloudflare":
        m["account_id"] = "a" * 32
    return m


class MultiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.cfg = dict(free_only=True, billing_disabled_confirmed=True)

    def registry(self, models):
        p = self.p / "multi-models.json"
        p.write_text(json.dumps(dict(version=1, models=models)))
        p.chmod(0o600)
        for m in models:
            p = self.p / (m["provider"] + ".key")
            p.write_text("test-key")
            p.chmod(0o600)

    def test_validate_rejects_paid_expired_and_bad_limits(self):
        m = model("openrouter", "vendor/model:free")
        self.assertEqual(len(mm.validate(dict(version=1, models=[m]))), 1)
        for change in (dict(model="vendor/model"), dict(zero_cost_confirmed=False),
                       dict(mode="paid"), dict(max_output_tokens=0),
                       dict(group="../x"), dict(units_per_call=2)):
            with self.assertRaises(ValueError):
                mm.validate(dict(version=1, models=[dict(m, **change)]))
        m["verified_at"] -= 5000000
        with self.assertRaises(ValueError):
            mm.validate(dict(version=1, models=[m]))
        m = model()
        m["verified_at"] -= 7200
        m["expires_at"] -= 7200
        self.assertEqual(mm.validate(dict(version=1, models=[m])), [])

    def test_private_registry_and_fail_closed(self):
        self.registry([model()])
        self.assertEqual(dispatch.eligible(self.p, self.cfg), ["gemini:gemini-test"])
        self.assertEqual(mm.load(self.p, dict(free_only=False)), [])
        (self.p / "multi-models.json").chmod(0o644)
        with self.assertRaises(ValueError):
            mm.load(self.p, self.cfg)

    def test_paid_cloudflare_and_duplicate_are_rejected(self):
        m = model("cloudflare", next(iter(mm.CF_PAID)))
        with self.assertRaises(ValueError):
            mm.validate(dict(version=1, models=[m]))
        with self.assertRaises(ValueError):
            mm.validate(dict(version=1, models=[model(), model()]))

    def test_shared_atomic_quota_and_restart(self):
        m = model()
        m["limits"]["requests_day"] = 4
        m["limits"]["requests_minute"] = 4
        db = self.p / "quota.db"
        mm.Budget(db)
        def run(i):
            return mm.Budget(db).reserve(dict(m, model="gemini-" + str(i)), str(i), 100)
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            result = list(pool.map(run, range(30)))
        self.assertEqual(sum(result), 4)
        self.assertFalse(mm.Budget(db).reserve(dict(m, group="other"), "new", 1))
        with sqlite3.connect(db) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 4)

    def test_duplicate_cooldown_and_rolling_window(self):
        b = mm.Budget(self.p / "q.db")
        m = model()
        self.assertTrue(b.reserve(m, "a", 1, now=100000))
        self.assertFalse(b.reserve(m, "a", 1, now=100001))
        b.cool("gemini", 60)
        self.assertFalse(b.reserve(m, "b", 1))
        self.assertTrue(b.reserve(m, "b", 1, now=time.time() + 61))

    def test_catalog_filters_prices_and_modalities(self):
        rows = [dict(id="a/b:free", pricing=dict(prompt="0", completion="0"),
                     architecture=dict(output_modalities=["text"])),
                dict(id="a/paid", pricing=dict(prompt="0.1", completion="0"),
                     architecture=dict(output_modalities=["text"])),
                dict(id="a/image:free", pricing=dict(prompt="0", completion="0"),
                     architecture=dict(output_modalities=["image"]))]
        self.assertEqual(setup.discover("openrouter", "key", fetch=lambda *_: dict(data=rows)), ["a/b:free"])
        self.assertFalse(setup.zero_price("NaN"))
        self.assertFalse(setup.zero_price(None))

    def test_catalog_gemini_pagination(self):
        calls = []
        def fetch(url, key):
            calls.append(url)
            return (dict(models=[dict(name="models/gemini-a", supportedGenerationMethods=["generateContent"])],
                         nextPageToken="next") if len(calls) == 1 else
                    dict(models=[dict(name="models/gemini-b", supportedGenerationMethods=["generateContent"])]))
        self.assertEqual(setup.discover("gemini", "key", fetch=fetch), ["gemini-a", "gemini-b"])
        self.assertEqual(len(calls), 2)

    def test_transports_and_zero_price_policy(self):
        cases = [
            ("gemini", "gemini-a", dict(candidates=[dict(finishReason="STOP", content=dict(parts=[dict(text="ok")]))])),
            ("groq", "llama-a", dict(choices=[dict(finish_reason="stop", message=dict(content="ok"))])),
            ("openrouter", "a/b:free", dict(choices=[dict(finish_reason="stop", message=dict(content="ok"))])),
            ("nvidia", "a/b", dict(choices=[dict(finish_reason="stop", message=dict(content="ok"))])),
            ("cohere", "command-a", dict(finish_reason="COMPLETE", message=dict(content=[dict(type="text", text="ok")]))),
            ("cloudflare", "@cf/meta/test", dict(success=True, result=dict(response="ok")))]
        for provider, name, response in cases:
            calls = []
            def transport(url, key, body):
                calls.append((url, body))
                return response
            self.assertEqual(mm.invoke(model(provider, name), "key", "{}", transport), "ok")
            if provider == "openrouter":
                self.assertEqual(calls[0][1]["provider"]["max_price"]["completion"], 0)

    def test_fallback_rejects_invalid_patch_and_reserves(self):
        self.registry([model(), model("groq", "llama-a")])
        payload = json.dumps(dict(files=[dict(path="a.py", before_sha256="abc", source="x")]))
        good = json.dumps([dict(path="a.py", before_sha256="abc", replacement="y")])
        calls = []
        def invoke(m, *_):
            calls.append(m["provider"])
            return "invalid" if len(calls) == 1 else good
        with patch.object(mm, "invoke", side_effect=invoke):
            self.assertEqual(mm.generate(self.p, self.cfg, "task", payload), good)
        self.assertEqual(len(calls), 2)
        with sqlite3.connect(self.p / "ledger.db") as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM ai22").fetchone()[0], 2)

    def test_http_auth_failure_cools_provider(self):
        self.registry([model()])
        payload = json.dumps(dict(files=[dict(path="a", before_sha256="abc", source="x")]))
        with patch.object(mm, "invoke", side_effect=urllib.error.HTTPError("url", 401, "", {}, None)):
            with self.assertRaisesRegex(RuntimeError, "capacity exhausted"):
                mm.generate(self.p, self.cfg, "task", payload)
        with sqlite3.connect(self.p / "multi-model-quota.db") as c:
            self.assertGreater(c.execute("SELECT until FROM cooldowns").fetchone()[0], time.time() + 80000)

    def test_patch_scope_and_duplicates(self):
        payload = json.dumps(dict(files=[dict(path="a", before_sha256="abc")]))
        good = dict(path="a", before_sha256="abc", replacement="x")
        self.assertTrue(mm.valid_patch(json.dumps([good]), payload))
        self.assertFalse(mm.valid_patch(json.dumps([good, good]), payload))
        self.assertFalse(mm.valid_patch(json.dumps([dict(good, path="../x")]), payload))

    def test_local_requires_installed_digest_and_rejects_cloud(self):
        digest = "a" * 64
        m = dict(model("ollama", "qwen:latest"), digest=digest)
        self.registry([m])
        self.assertEqual(len(mm.load(self.p, self.cfg)), 1)
        self.assertFalse(mm.valid_model("ollama", "qwen:cloud"))
        with self.assertRaises(ValueError):
            mm.validate(dict(version=1, models=[dict(m, digest="missing")]))
        def fetch(path, body=None):
            return (dict(models=[dict(name="qwen:latest", digest=digest)]) if path == "/api/tags"
                    else dict(capabilities=["completion"]))
        self.assertEqual(mm.local_digest("qwen:latest", fetch), digest)
        def remote(path, body=None):
            return (dict(models=[dict(name="qwen:latest", digest=digest)]) if path == "/api/tags"
                    else dict(capabilities=["completion"], remote_host="remote"))
        with self.assertRaises(ValueError):
            mm.local_digest("qwen:latest", remote)

    def test_model_health_does_not_disable_other_models(self):
        b = mm.Budget(self.p / "q.db")
        a = model()
        b.outcome(a, False, 60)
        self.assertFalse(b.reserve(a, "a", 1))
        self.assertTrue(b.reserve(dict(a, model="gemini-other"), "b", 1))


if __name__ == "__main__":
    unittest.main()
