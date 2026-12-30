"""Offline dashboard and installer checks. No system services or API calls."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

import install_usage_upgrade as installer
import worker_dashboard as dash
from test_worker_dashboard import fixture, MODEL
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import usage_meter as meter


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_override_is_idempotent_and_refuses_changes(self):
        p = self.root / "unit.d" / "override.conf"
        self.assertTrue(installer.write_override(p, "first"))
        self.assertFalse(installer.write_override(p, "first"))
        with self.assertRaises(ValueError):
            installer.write_override(p, "different")
        self.assertEqual(p.read_text(), "first")

    def test_private_config_rejects_public_files(self):
        p = self.root / "config"
        p.write_text('{"free_only":true}')
        p.chmod(0o644)
        with self.assertRaises(ValueError):
            installer.private_config(p)
        p.chmod(0o600)
        self.assertTrue(installer.private_config(p)["free_only"])

    def test_idle_and_interrupted(self):
        fixture(self.root)
        self.assertFalse(installer.idle(self.root / "service-backlog.db"))
        import sqlite3
        with sqlite3.connect(self.root / "service-backlog.db") as db:
            db.execute("UPDATE backlog SET state='PASS' WHERE state='RUNNING'")
        self.assertTrue(installer.idle(self.root / "service-backlog.db"))
        with sqlite3.connect(self.root / "service-backlog.db") as db:
            db.execute("UPDATE backlog SET state='INTERRUPTED' WHERE state='PENDING'")
        self.assertFalse(installer.idle(self.root / "service-backlog.db"))

    def test_canary_override_only_for_matching_campaign(self):
        home, runtime = self.root / "home", self.root / "runtime"
        runner = home / ".local/share/hybrid-worker/canary-campaign-v1/runner.py"
        runner.parent.mkdir(parents=True)
        runtime.mkdir()
        runner.write_text("same")
        (runtime / "scheduled_canaries.py").write_text("same")
        old = home / ".local/share/hybrid-worker/runtime-upgrade" / installer.OLD
        spec = str(runner) + " --runtime " + str(old)
        with patch.object(installer, "properties", return_value={"LoadState": "loaded", "ExecStart": spec}):
            result = installer.canary_override(self.root, runtime, "/usr/bin/python3", home, "a"*40)
            self.assertIn("meter_canary.py", result[1])
            runner.write_text("changed")
            self.assertIsNone(installer.canary_override(self.root, runtime, "/usr/bin/python3", home, "a"*40))

    def test_real_receipts_in_html_and_local_api(self):
        fixture(self.root)
        with meter.measure(self.root / "ledger.db", "ticket", "gemini", "gemini-test", "HW-SD-001"):
            meter.observe({"modelVersion": "gemini-test-001", "usageMetadata": {
                "promptTokenCount": 80, "candidatesTokenCount": 10, "totalTokenCount": 95}})
        view = dash.collect(self.root, [MODEL], time.time())
        html = dash.render(view, "Ενεργός", "7d")
        self.assertIn("95", html)
        self.assertIn("gemini-test-001", html)
        self.assertIn("Ημερήσια χρήση UTC", html)
        server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        server.RequestHandlerClass = dash.handler_for(lambda: (view, "Ενεργός"), server.server_port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f"http://127.0.0.1:{server.server_port}"
        with opener.open(base + "/api/usage?period=7d") as response:
            data = json.load(response)
        self.assertEqual(data["total"]["tokens"]["total_tokens"], 95)
        self.assertEqual(data["total"]["field_counts"]["input_tokens"], 1)
        self.assertEqual(data["recent"][0]["reported_model"], "gemini-test-001")
        self.assertNotIn("ticket", json.dumps(data))
        with self.assertRaises(urllib.error.HTTPError) as err:
            opener.open(base + "/api/usage?period=invalid")
        self.assertEqual(err.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
