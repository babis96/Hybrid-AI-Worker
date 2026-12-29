"""Offline Kilo enrollment and request contracts. No network or credentials."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import configure_multi_models as config
import multi_models as models


def entry():
    now = int(time.time())
    return dict(provider="kilo", model="vendor/model:free", group="kilo-account",
                mode="zero_price", verified_at=now - 1, expires_at=now + 3600,
                zero_cost_confirmed=True, kilo_no_paid_routes_confirmed=True, enabled=True,
                max_output_tokens=200, max_input_bytes=4096, units_per_call=1,
                limits=dict(requests_minute=2, requests_day=10, tokens_minute=5000,
                            tokens_day=50000, units_day=10))


class KiloFreeTests(unittest.TestCase):
    def test_only_explicit_free_model_ids(self):
        self.assertTrue(models.valid_model("kilo", "vendor/model-v2:free"))
        for name in ("vendor/model", "vendor/model:paid", "kilo-auto/free",
                     "kilo-auto/model:free", "vendor/model:free:other",
                     "vendor/../model:free", "openrouter/free"):
            self.assertFalse(models.valid_model("kilo", name), name)

    def test_account_confirmation_is_required(self):
        row = entry()
        self.assertEqual(len(models.validate(dict(version=1, models=[row]))), 1)
        for value in (None, False, "true", 1):
            with self.assertRaises(ValueError):
                models.validate(dict(version=1, models=[dict(row, kilo_no_paid_routes_confirmed=value)]))
        del row["kilo_no_paid_routes_confirmed"]
        with self.assertRaises(ValueError):
            models.validate(dict(version=1, models=[row]))

    def test_catalog_requires_zero_prices_and_free_ids(self):
        rows = [
            {"id": "vendor/good:free", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "vendor/paid:free", "pricing": {"prompt": "0.001", "completion": "0"}},
            {"id": "vendor/missing:free", "pricing": {"prompt": "0"}},
            {"id": "vendor/request:free", "pricing": {"prompt": "0", "completion": "0", "request": "1"}},
            {"id": "vendor/normal", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "kilo-auto/model:free", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "vendor/nan:free", "pricing": {"prompt": "NaN", "completion": "0"}},
        ]
        seen = []
        def fetch(url, key):
            seen.append((url, key))
            return {"data": rows}
        self.assertEqual(config.discover("kilo", "fixture", fetch=fetch), ["vendor/good:free"])
        self.assertEqual(seen, [("https://ai-gateway.kilo.ai/api/v1/models", "fixture")])

    def test_request_disables_fallbacks_and_caps_price(self):
        calls = []
        def transport(url, key, body):
            calls.append((url, key, body))
            return {"choices": [{"finish_reason": "stop", "message": {"content": "result"}}]}
        self.assertEqual(models.invoke(entry(), "fixture", "public fixture", transport), "result")
        url, key, body = calls[0]
        self.assertEqual(url, "https://ai-gateway.kilo.ai/api/v1/chat/completions")
        self.assertEqual(key, "fixture")
        self.assertEqual(body["provider"], {"allow_fallbacks": False,
                                           "max_price": {"prompt": 0, "completion": 0}})
        with self.assertRaises(ValueError):
            models.invoke(dict(entry(), model="vendor/paid"), "fixture", "fixture", transport)
        with self.assertRaises(ValueError):
            models.invoke(dict(entry(), kilo_no_paid_routes_confirmed=False), "fixture", "fixture", transport)
        self.assertEqual(len(calls), 1)

    def test_declined_account_confirmation_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d, \
             patch.object(config.getpass, "getpass", return_value="fixture"), \
             patch.object(config, "discover", return_value=["vendor/model:free"]), \
             patch("builtins.input", side_effect=["all", "NO"]), \
             patch.object(config, "private_write") as write:
            config.enroll(Path(d), "kilo")
            write.assert_not_called()

    def test_enrollment_records_confirmation_without_inference(self):
        inputs = ["all", "NO-BYOK", "FREE", "2", "10", "5000", "50000", "10", "200", "4096"]
        with tempfile.TemporaryDirectory() as d, \
             patch.object(config.getpass, "getpass", return_value="fixture"), \
             patch.object(config, "discover", return_value=["vendor/model:free"]), \
             patch("builtins.input", side_effect=inputs), \
             patch.object(config, "private_write") as write, \
             patch.object(models, "invoke", side_effect=AssertionError("inference forbidden")):
            config.enroll(Path(d), "kilo")
            import json
            registry = json.loads(write.call_args_list[-1].args[1])
            self.assertIs(registry["models"][0]["kilo_no_paid_routes_confirmed"], True)
            self.assertEqual(len(models.validate(registry)), 1)


if __name__ == "__main__":
    unittest.main()
