import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bulk_enroll_free as bulk


class BulkEnrollmentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        cfg = self.p / "service-config.json"
        cfg.write_text(json.dumps(dict(free_only=True, billing_disabled_confirmed=True)))
        cfg.chmod(0o600)

    def test_profile_limits_and_rejects_bad_values(self):
        limits, out, size, units = bulk.profile("groq", "rpm=100 rpd=1000 tpm=8000")
        self.assertEqual((limits["requests_minute"], limits["requests_day"]), (15, 450))
        self.assertLessEqual(2 * size + out + 2048, 8000)
        self.assertEqual(units, 1)
        for raw in ("rpm=0 rpd=20 tpm=8000", "rpm=1 rpm=2 rpd=2 tpm=8000",
                    "rpm=1 rpd=2 tpm=100", "rpm=1 rpd=2 tpm=8000 units=2"):
            with self.assertRaises(ValueError):
                bulk.profile("groq", raw)

    def test_cloudflare_requires_bound(self):
        with self.assertRaises(ValueError):
            bulk.profile("cloudflare", "rpm=5 rpd=20 tpm=250000")
        limits, _, _, units = bulk.profile("cloudflare", "rpm=5 rpd=100 tpm=250000 units=300")
        self.assertEqual((limits["requests_day"], limits["units_day"], units), (26, 8000, 300))
        with self.assertRaises(ValueError):
            bulk.profile("cloudflare", "rpm=5 rpd=20 tpm=250000 units=9000")

    def test_selection_bounds(self):
        self.assertEqual(bulk.select(["a", "b"], "2,2"), ["b"])
        self.assertEqual(bulk.select(["a", "b"], "all"), ["a", "b"])
        with self.assertRaises(ValueError):
            bulk.select(["a"], "0")

    def test_enrollment_preserves_other_provider_and_private_key(self):
        self.assertTrue(bulk.enroll(self.p, "openrouter",
            ask=(lambda prompts: lambda _: next(prompts))(iter(["all", "", "FREE"])),
            catalog=lambda *_: ["a/b:free"], getkey=lambda _: "test-key"))
        self.assertTrue(bulk.enroll(self.p, "groq",
            ask=(lambda prompts: lambda _: next(prompts))(iter(["all", "rpm=3 rpd=20 tpm=8000", "FREE"])),
            catalog=lambda *_: ["llama-test"], getkey=lambda _: "other-key"))
        rows = json.loads((self.p / "multi-models.json").read_text())["models"]
        self.assertEqual({m["provider"] for m in rows}, {"openrouter", "groq"})
        for f in ("multi-models.json", "openrouter.key", "groq.key"):
            self.assertEqual((self.p / f).stat().st_mode & 0o077, 0)

    def test_no_confirmation_no_files(self):
        self.assertFalse(bulk.enroll(self.p, "nvidia",
            ask=(lambda prompts: lambda _: next(prompts))(iter(["all", "rpm=3 rpd=20 tpm=8000", "NO"])),
            catalog=lambda *_: ["vendor/model"], getkey=lambda _: "test-key"))
        self.assertFalse((self.p / "nvidia.key").exists())
        self.assertFalse((self.p / "multi-models.json").exists())

    def test_cohere_trial_and_ollama_cloud_not_enrolled(self):
        def forbidden(*_):
            raise AssertionError("catalog must not be called")
        for provider in ("cohere", "ollama"):
            self.assertFalse(bulk.enroll(self.p, provider, ask=lambda _: "", catalog=forbidden))

    def test_local_digest_and_cloudflare_account(self):
        self.assertTrue(bulk.enroll(self.p, "ollama",
            ask=(lambda prompts: lambda _: next(prompts))(iter(
                ["LOCAL", "all", "", "FREE"])),
            catalog=lambda *_: ["qwen:latest"], digest=lambda _: "a" * 64))
        self.assertTrue(bulk.enroll(self.p, "cloudflare",
            ask=(lambda prompts: lambda _: next(prompts))(iter(
                ["b" * 32, "all", "rpm=5 rpd=20 tpm=250000 units=100", "FREE"])),
            catalog=lambda *_: ["@cf/meta/example"], getkey=lambda _: "test-key"))
        rows = json.loads((self.p / "multi-models.json").read_text())["models"]
        self.assertEqual(rows[0]["digest"], "a" * 64)
        self.assertEqual(rows[1]["account_id"], "b" * 32)

    def test_smoke_uses_quota_and_does_not_store_response(self):
        bulk.enroll(self.p, "openrouter",
            ask=(lambda prompts: lambda _: next(prompts))(iter(["all", "", "FREE"])),
            catalog=lambda *_: ["a/b:free"], getkey=lambda _: "test-key")
        def fake(m, key, payload):
            return json.dumps([dict(path="sample.py", before_sha256=json.loads(payload)["files"][0]["before_sha256"],
                                    replacement="VALUE = 2\n")])
        with patch.object(bulk, "invoke", side_effect=fake) as call:
            bulk.smoke(self.p, ["openrouter"])
            self.assertEqual(call.call_count, 1)
        self.assertTrue((self.p / "multi-model-quota.db").exists())
        self.assertTrue((self.p / "ledger.db").exists())


if __name__ == "__main__":
    unittest.main()
