from pathlib import Path
import tempfile
import unittest

from free_ai_registry import ProviderQuota


class GroupIdentityContract(unittest.TestCase):
    def test_blank_group_refused_before_database_creation(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "quota.db"
            with self.assertRaises(ValueError):
                ProviderQuota(db, Path(d) / "registry.json", {"gemini": "   "})
            self.assertFalse(db.exists())

    def test_named_group_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "quota.db"
            ProviderQuota(db, Path(d) / "registry.json", {"gemini": "account-1"})
            self.assertTrue(db.exists())
