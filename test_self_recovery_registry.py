import json
import tempfile
import unittest
from pathlib import Path

from free_ai_registry import ProviderQuota


class RegistryRecovery(unittest.TestCase):
    def test_invalid_group_before_creation(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "quota.db"
            for value in ("", "  ", None, 1):
                with self.assertRaises(ValueError):
                    ProviderQuota(db, Path(d) / "registry.json", {"groq": value})
                self.assertFalse(db.exists())

    def test_named_group(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "quota.db"
            ProviderQuota(db, Path(d) / "registry.json", {"groq": "account"})
            self.assertTrue(db.exists())

    def test_group_quota_and_mapping(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            providers = [{"id": name, "source": "https://example.invalid/free", "enabled": True,
                "quota_hint": 2, "unit": "requests/day", "verification": "verified_free",
                "authorized_paid": False} for name in ("groq", "openrouter")]
            registry = path / "registry.json"
            registry.write_text(json.dumps({"schema_version": 1, "default_policy": "deny", "providers": providers}))
            quota = ProviderQuota(path / "quota.db", registry, {"groq": "account", "openrouter": "account"})
            self.assertTrue(quota.reserve("groq", "one"))
            self.assertFalse(quota.reserve("openrouter", "one"))
            self.assertTrue(quota.reserve("openrouter", "two"))
            self.assertFalse(quota.reserve("groq", "three"))
