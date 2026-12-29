import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import provider_dispatch as pd

class ProviderDispatchTests(unittest.TestCase):
    def test_rotation_is_deterministic_and_keeps_all_providers(self):
        names = ["gemini", "groq", "openrouter"]
        first = pd.ordered(names, "HW-SD-001", 0)
        self.assertEqual(first, pd.ordered(names, "HW-SD-001", 0))
        self.assertEqual(set(first), set(names))
        self.assertGreater(len({pd.ordered(names, "HW-SD-" + str(i), 0)[0] for i in range(50)}), 1)

    def test_group_extension_cannot_reassign_existing_provider(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "quota.db"
            pd.extend_groups(db, {"groq": "account"})
            pd.extend_groups(db, {"groq": "account", "openrouter": "other"})
            with self.assertRaises(ValueError):
                pd.extend_groups(db, {"groq": "new", "openrouter": "other"})
            with self.assertRaises(ValueError):
                pd.extend_groups(db, {"groq": "account"})

    def test_paid_openrouter_is_rejected(self):
        with self.assertRaises(ValueError):
            pd.compatible("openrouter", "vendor/paid", "fixture", "prompt")

    def test_openrouter_request_has_zero_price_cap(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n):
                return b'{"choices":[{"finish_reason":"stop","message":{"content":"[]"}}]}'
        class Opener:
            def open(self, request, timeout):
                self.request = request
                return Response()
        opener = Opener()
        self.assertEqual(pd.compatible("openrouter", "vendor/model:free", "fixture", "prompt", opener), "[]")
        body = json.loads(opener.request.data)
        self.assertEqual(body["provider"]["max_price"], {"prompt": 0, "completion": 0, "request": 0})
        self.assertFalse(body["provider"]["allow_fallbacks"])
        self.assertEqual(opener.request.full_url, pd.ENDPOINTS["openrouter"])

    def test_incomplete_response_rejected(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, n): return b'{"choices":[{"finish_reason":"length","message":{"content":"[]"}}]}'
        class Opener:
            def open(self, request, timeout): return Response()
        with self.assertRaises(ValueError):
            pd.compatible("groq", "test-model", "fixture", "prompt", Opener())

    def test_gemini_requires_existing_free_configuration(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(pd, "private_read", return_value="fixture"):
                self.assertEqual(pd.eligible(Path(d), {"free_only": True, "billing_disabled_confirmed": True}), ["gemini"])
                self.assertEqual(pd.eligible(Path(d), {"free_only": True}), [])

    def test_expired_attestation_never_activates(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            a = p / "provider-attestations.json"
            a.write_text(json.dumps({"groq": {"model": "model", "expires_at": 1,
                         "zero_cost_enforced": True, "upstream_group": "groq"}}))
            reg = {"schema_version": 1, "default_policy": "deny", "providers": [
                {"id": "groq", "source": "https://console.groq.com/docs/rate-limits",
                 "enabled": True, "quota_hint": 10, "unit": "requests/day",
                 "verification": "verified_free", "authorized_paid": False}]}
            (p / "free_ai_registry.json").write_text(json.dumps(reg))
            (p / "groq.key").write_text("fixture")
            with patch.object(pd, "private_read", side_effect=lambda f: f.read_text()):
                self.assertEqual(pd.eligible(p, {}, now=2), [])
                self.assertEqual(pd.eligible(p, {}, now=0), ["groq"])

if __name__ == "__main__":
    unittest.main()
