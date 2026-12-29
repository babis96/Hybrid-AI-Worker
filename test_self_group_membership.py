import json
import tempfile
import unittest
from pathlib import Path
from free_ai_registry import ProviderQuota


class GroupMembershipContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.registry = self.root / "registry.json"
        providers = [{"id": name, "source": "https://example.invalid/free",
                      "enabled": True, "quota_hint": 2, "unit": "requests/day",
                      "verification": "verified_free", "authorized_paid": False}
                     for name in ("groq", "openrouter")]
        self.registry.write_text(json.dumps({"schema_version": 1, "default_policy": "deny",
                                             "providers": providers}))

    def test_unmapped_provider_denied_when_groups_configured(self):
        quota = ProviderQuota(self.root / "q.db", self.registry, {"groq": "account"})
        self.assertFalse(quota.reserve("openrouter", "unmapped"))

    def test_mapped_provider_and_duplicate(self):
        quota = ProviderQuota(self.root / "q.db", self.registry, {"groq": "account"})
        self.assertTrue(quota.reserve("groq", "one"))
        self.assertFalse(quota.reserve("groq", "one"))

    def test_standalone_mode_preserved(self):
        quota = ProviderQuota(self.root / "q.db", self.registry)
        self.assertTrue(quota.reserve("openrouter", "one"))

    def test_shared_group_quota(self):
        quota = ProviderQuota(self.root / "q.db", self.registry,
                              {"groq": "account", "openrouter": "account"})
        self.assertTrue(quota.reserve("groq", "one"))
        self.assertTrue(quota.reserve("openrouter", "two"))
        self.assertFalse(quota.reserve("groq", "three"))


if __name__ == "__main__":
    unittest.main()
