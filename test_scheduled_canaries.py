import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
import urllib.error
from contextlib import closing, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import scheduled_canaries as campaign


class CampaignTests(unittest.TestCase):
    def setUp(self):
        import certify_models
        import multi_models
        from cloudflare_policy import required_units
        from quota_reconciliation import reconcile
        from unified_budget import open_budget
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        now = int(time.time())
        limits = dict(requests_minute=10, requests_day=2, tokens_minute=250000,
                      tokens_day=5000000, units_day=10000)
        self.models = [
            dict(provider="cloudflare", model=name, group="account", mode="workers_free",
                 account_id="a" * 32, verified_at=now - 1, expires_at=now + 3600,
                 enabled=True, zero_cost_confirmed=True, max_input_bytes=2048,
                 max_output_tokens=512, limits=limits,
                 units_per_call=required_units(name, 2048, 512))
            for name in campaign.TARGETS
        ]
        (self.p / "multi-models.json").write_text(json.dumps({"version": 1, "models": self.models}))
        (self.p / "cloudflare.key").write_text("fixture")
        for path in (self.p / "multi-models.json", self.p / "cloudflare.key"):
            path.chmod(0o600)
        cfg = {"free_only": True, "billing_disabled_confirmed": True}
        self.assertEqual(len(multi_models.load(self.p, cfg)), 4)
        self.budget = open_budget(self.p)
        reconcile(self.p, self.models)
        self.calls = []
        self.classify = certify_models.classify_smoke
        self.handle = multi_models.handle_http_failure

    def transport(self, model, key, payload):
        self.calls.append(model["model"])
        item = json.loads(payload)["files"][0]
        return json.dumps([dict(path=item["path"], before_sha256=item["before_sha256"],
                                replacement="VALUE = 2\n")])

    @staticmethod
    def read_key(path):
        return path.read_text()

    def dispatch(self, p, model, budget, transport=None):
        return campaign.dispatch(p, model, budget, transport or self.transport,
                                 self.classify, self.handle, self.read_key)

    def tick(self, dispatch=None):
        with redirect_stdout(io.StringIO()):
            return campaign.run_campaign(self.p, self.models, self.budget,
                                         dispatch or self.dispatch, campaign.receipts)

    def test_daily_limit_then_resume_without_duplicate_requests(self):
        first, done = self.tick()
        self.assertFalse(done)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(first[campaign.TARGETS[0]], "PASS")
        self.assertTrue(first[campaign.TARGETS[2]].startswith("DEFERRED"))
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            db.execute("UPDATE reservations SET created=created-86401")
            db.commit()
        second, done = self.tick()
        self.assertTrue(done)
        self.assertEqual(self.calls, list(campaign.TARGETS))
        self.assertTrue(all(value == "PASS" for value in second.values()))
        self.tick()
        self.assertEqual(len(self.calls), 4)

    def test_reservation_without_receipt_never_retried(self):
        first = self.models[0]
        self.assertTrue(self.budget.reserve(first, campaign.ticket_for(first), 4000, shared=True))
        self.assertEqual(campaign.receipts(self.p)[first["model"]], "UNCERTAIN")
        self.tick()
        self.assertNotIn(first["model"], self.calls)

    def test_invalid_response_is_terminal_and_not_retried(self):
        def transport(model, key, body):
            self.calls.append(model["model"])
            return "plain text"
        def dispatch(p, model, budget):
            return self.dispatch(p, model, budget, transport)
        results, _ = self.tick(dispatch)
        self.assertEqual(results[campaign.TARGETS[0]], "INVALID_JSON")
        self.tick(dispatch)
        self.assertEqual(len(self.calls), 2)

    def test_http_rate_limit_keeps_provider_cooldown(self):
        def transport(model, key, body):
            self.calls.append(model["model"])
            raise urllib.error.HTTPError("https://example.invalid", 429, "", {"Retry-After": "120"},
                                         io.BytesIO(b""))
        def dispatch(p, model, budget):
            return self.dispatch(p, model, budget, transport)
        results, done = self.tick(dispatch)
        self.assertFalse(done)
        self.assertEqual(results[campaign.TARGETS[0]], "HTTP_429")
        self.assertTrue(results[campaign.TARGETS[1]].startswith("DEFERRED"))
        self.assertEqual(len(self.calls), 1)

    def test_network_failure_is_not_retried(self):
        def transport(model, key, body):
            self.calls.append(model["model"])
            raise urllib.error.URLError("fixture")
        def dispatch(p, model, budget):
            return self.dispatch(p, model, budget, transport)
        self.tick(dispatch)
        self.tick(dispatch)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(campaign.receipts(self.p)[campaign.TARGETS[0]], "NETWORK")

    def test_missing_targets_are_deferred(self):
        self.models = []
        results, done = self.tick()
        self.assertFalse(done)
        self.assertTrue(all(value == "DEFERRED not eligible" for value in results.values()))
        self.assertEqual(self.calls, [])

    def test_manifest_is_private_and_never_renews_on_reinstall(self):
        runtime = self.p / "runtime"
        original = campaign.manifest(self.p, runtime, "a" * 64, create=True)
        self.assertEqual(original, campaign.manifest(self.p, runtime, "a" * 64, create=True))
        path = self.p / (campaign.CAMPAIGN + ".json")
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertEqual(original["expires"] - original["created"], campaign.LIFETIME)
        with self.assertRaises(ValueError):
            campaign.manifest(self.p, runtime, "b" * 64)
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            campaign.manifest(self.p, runtime, "a" * 64)

    def test_expiry_disables_timer_even_if_runtime_is_missing(self):
        home = self.p / "home"
        config = home / ".config/hybrid-worker"
        config.mkdir(parents=True, mode=0o700)
        runtime = home / "missing-runtime"
        source_hash = hashlib.sha256(Path(campaign.__file__).read_bytes()).hexdigest()
        with patch.object(campaign.time, "time", return_value=1000):
            campaign.manifest(config, runtime, source_hash, create=True)
        with patch.object(campaign.Path, "home", return_value=home), \
                patch.object(campaign.time, "time", return_value=1000 + campaign.LIFETIME), \
                patch.object(campaign, "git_check", side_effect=AssertionError("runtime checked")), \
                patch.object(campaign, "disable_timer") as disable, redirect_stdout(io.StringIO()):
            self.assertEqual(campaign.main(["--tick", "--runtime", str(runtime)]), 0)
            disable.assert_called_once()

    def test_existing_files_are_never_overwritten(self):
        path = self.p / "unit"
        self.assertTrue(campaign.write_once(path, b"one"))
        self.assertFalse(campaign.write_once(path, b"one"))
        with self.assertRaises(ValueError):
            campaign.write_once(path, b"two")
        self.assertEqual(path.read_bytes(), b"one")
        link = self.p / "link"
        link.symlink_to(path)
        with self.assertRaises(OSError):
            campaign.write_once(link, b"one")

    def test_install_is_idempotent_and_does_not_replace_other_units(self):
        home = self.p / "home"
        home.mkdir()
        units = home / ".config/systemd/user"
        runtime = home / "runtime"
        source = b"fixture script"
        calls = []
        with patch.object(campaign.Path, "home", return_value=home), \
                patch.object(campaign, "unit_folder", return_value=units), \
                patch.object(campaign, "worker_python", return_value="/usr/bin/python3"), \
                patch.object(campaign, "systemctl", side_effect=lambda *a: calls.append(a)), \
                redirect_stdout(io.StringIO()):
            campaign.install(self.p, runtime, source)
            campaign.install(self.p, runtime, source)
            unit = units / (campaign.UNIT + ".timer")
            self.assertIn("OnCalendar=hourly", unit.read_text())
            self.assertIn(("enable", "--now", campaign.UNIT + ".timer"), calls)
            unit.write_text("different")
            with self.assertRaises(ValueError):
                campaign.install(self.p, runtime, source)
            self.assertEqual(unit.read_text(), "different")

    def test_worker_interpreter_preserves_venv_path(self):
        executable = "/usr/bin/python3"
        with patch.object(campaign, "systemctl", return_value="path=" + executable + " ; argv[]=..."):
            self.assertEqual(campaign.worker_python(), executable)
        with patch.object(campaign, "systemctl", return_value="path=/missing/python3 ;"):
            with self.assertRaises(ValueError):
                campaign.worker_python()

    def test_lock_excludes_a_second_run(self):
        with campaign.campaign_lock(self.p):
            with self.assertRaises(BlockingIOError):
                with campaign.campaign_lock(self.p):
                    self.fail("lock was not exclusive")

    def test_log_uses_stable_public_receipts_and_respects_configuration(self):
        self.tick()
        lines = []
        store = SimpleNamespace(ensure_line=lambda *args: lines.append(args))
        connect = lambda p: store
        self.assertTrue(campaign.publish(self.p, {"self_log_enabled": False}, connect))
        self.assertEqual(lines, [])
        self.assertTrue(campaign.publish(self.p, {"self_log_enabled": True}, connect))
        self.assertTrue(campaign.publish(self.p, {"self_log_enabled": True}, connect))
        self.assertEqual(lines[0], lines[1])
        self.assertEqual(lines[0][0], "log")
        self.assertNotIn("fixture", lines[0][2])
        def unavailable(p):
            raise RuntimeError("private diagnostic")
        with redirect_stdout(io.StringIO()):
            self.assertFalse(campaign.publish(self.p, {"self_log_enabled": True}, unavailable))

    def test_invalid_receipt_status_is_rejected(self):
        self.tick()
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            db.execute("UPDATE model_events SET status='unexpected private text'")
            db.commit()
        with self.assertRaises(ValueError):
            campaign.receipts(self.p)


if __name__ == "__main__":
    unittest.main()
