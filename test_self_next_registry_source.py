import json
from pathlib import Path
import tempfile
import unittest

from free_ai_registry import load_registry


class RegistrySourceContract(unittest.TestCase):
    def load(self, source):
        data = {"schema_version": 1, "default_policy": "deny", "providers": [
            {"id": "gemini", "source": source, "enabled": False, "quota_hint": None,
             "unit": None, "verification": "pending_revalidation", "authorized_paid": False}]}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "registry.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            return load_registry(p)

    def test_secret_bearing_source_rejected(self):
        accepted = []
        for url in ("https://user:password@example.org/docs", "https://example.org/docs?key=secret",
                    "https://example.org/docs#secret"):
            try:
                self.load(url)
                accepted.append(url)
            except ValueError:
                pass
        self.assertEqual(accepted, [])

    def test_plain_https_source_preserved(self):
        self.assertIn("gemini", self.load("https://example.org/docs"))
