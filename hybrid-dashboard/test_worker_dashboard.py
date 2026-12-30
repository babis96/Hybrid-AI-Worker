import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import install_worker_dashboard as installer
import worker_dashboard as dash


NOW = 1798500000.0
MODEL = {"provider": "gemini", "model": "gemini-test", "group": "g",
         "max_input_bytes": 65536, "max_output_tokens": 4096, "units_per_call": 1,
         "limits": {"requests_minute": 15, "requests_day": 20, "tokens_minute": 250000,
                    "tokens_day": 5000000, "units_day": 20}}


def fixture(root):
    with sqlite3.connect(root / "ledger.db") as db:
        db.executescript("""
            CREATE TABLE worker_migrations(name TEXT PRIMARY KEY);
            INSERT INTO worker_migrations VALUES('provider-ledger-v1');
            CREATE TABLE budget(day TEXT PRIMARY KEY, used INTEGER);
            CREATE TABLE ai22(identity TEXT PRIMARY KEY, day TEXT);
            CREATE TABLE api_rate(identity TEXT PRIMARY KEY, ts REAL, tokens INTEGER);
            CREATE TABLE account_groups(provider TEXT PRIMARY KEY, account_group TEXT);
            CREATE TABLE cooldowns(provider TEXT PRIMARY KEY, until REAL);
            CREATE TABLE model_health(provider TEXT, model TEXT, ok INTEGER, failed INTEGER, until REAL);
            CREATE TABLE reservations(identity TEXT PRIMARY KEY, provider TEXT, account_group TEXT,
                model TEXT, created REAL, tokens INTEGER, units INTEGER);
            CREATE TABLE model_events(ticket TEXT PRIMARY KEY, provider TEXT, model TEXT, status TEXT,
                elapsed_ms INTEGER, ts REAL);
            INSERT INTO account_groups VALUES('gemini','g');
        """)
        for task, attempt, status in (("HW-SD-001", 0, "pass"), ("HW-SD-002", 0, "invalid"),
                                      ("HW-SD-002", 1, None)):
            ticket = f"{task}::{attempt}::{dash.model_digest('gemini', 'gemini-test')}"
            ts = NOW - 100 - attempt
            db.execute("INSERT INTO reservations VALUES(?,?,?,?,?,?,?)",
                       (ticket, "gemini", "g", "gemini-test", ts, 100, 1))
            if status:
                db.execute("INSERT INTO model_events VALUES(?,?,?,?,?,?)",
                           (hashlib.sha256(ticket.encode()).hexdigest(), "gemini", "gemini-test", status, 5, ts))
        for ticket in ("certify:123:abc", "HW-SD-001::2::00000000000000000000",
                       "HW-SD-999::0::" + dash.model_digest("gemini", "gemini-test")):
            db.execute("INSERT INTO reservations VALUES(?,?,?,?,?,?,?)",
                       (ticket, "gemini", "g", "gemini-test", NOW - 200, 100, 1))
        day = dash.datetime.fromtimestamp(NOW, dash.timezone.utc).date().isoformat()
        db.execute("INSERT INTO ai22 VALUES('one',?)", (day,))
        db.execute("INSERT INTO budget VALUES(?,2)", (day,))
    with sqlite3.connect(root / "service-backlog.db") as db:
        db.execute("CREATE TABLE backlog(id TEXT PRIMARY KEY, state TEXT, payload TEXT)")
        db.executemany("INSERT INTO backlog VALUES(?,?,?)",
                       [("HW-SD-001", "PASS", "private"), ("HW-SD-002", "RUNNING", "private"),
                        ("HW-SD-003", "PENDING", "private")])


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        fixture(self.root)

    def test_collection_links_only_verified_ticket_shapes(self):
        v = dash.collect(self.root, [MODEL], NOW)
        self.assertEqual(v["today"], 3)
        self.assertEqual(v["total"], 3)
        self.assertEqual(v["requests24"], 6)
        self.assertEqual(v["tokens24"], 600)
        self.assertEqual(v["task_count"], 2)
        self.assertEqual(v["models"][0]["valid"], 1)
        self.assertEqual(v["models"][0]["failed"], 1)
        self.assertEqual(v["models"][0]["unknown"], 1)
        self.assertEqual(v["models"][0]["tasks"], 2)
        self.assertEqual(v["models"][0]["task_pass"], 1)
        self.assertEqual(v["models"][0]["task_fail"], 0)
        self.assertEqual(v["states"]["PENDING"], 1)
        self.assertEqual(len(v["attempts"]), 3)

    def test_collection_does_not_change_databases(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        dash.collect(self.root, [MODEL], NOW)
        after = {p.name: p.read_bytes() for p in self.root.iterdir()}
        self.assertEqual(before, after)

    def test_missing_database_is_not_created(self):
        other = self.root / "missing"
        other.mkdir()
        with self.assertRaises(FileNotFoundError):
            dash.collect(other, [MODEL], NOW)
        self.assertEqual(list(other.iterdir()), [])

    def test_missing_migration_fails_closed(self):
        with sqlite3.connect(self.root / "ledger.db") as db:
            db.execute("DELETE FROM worker_migrations")
        with self.assertRaises(ValueError):
            dash.collect(self.root, [MODEL], NOW)

    def test_readiness_uses_group_and_cooldowns(self):
        base = {"today": 0, "minute_count": 0, "minute_tokens": 0, "groups": {"gemini": "g"},
                "cool": {}, "health": {}, "reservations": []}
        self.assertEqual(dash.readiness(MODEL, base, NOW, 300), "Έτοιμο τοπικά")
        for update, expected in (({"cool": {"gemini": NOW + 1}}, "Αναμονή παρόχου"),
                                 ({"health": {("gemini", "gemini-test"): NOW + 1}}, "Αναμονή μοντέλου"),
                                 ({"groups": {"gemini": "different"}}, "Ασυμφωνία λογαριασμού"),
                                 ({"today": 450}, "Κοινό όριο"),
                                 ({"reservations": [("g", NOW, 1, 20)]}, "Ημερήσιο όριο")):
            with self.subTest(update=update):
                self.assertEqual(dash.readiness(MODEL, {**base, **update}, NOW, 300), expected)

    def test_render_escapes_and_excludes_payload(self):
        v = dash.collect(self.root, [{**MODEL, "model": '<img src=x onerror=alert(1)>'}], NOW)
        body = dash.render(v, "<script>bad</script>")
        self.assertNotIn("<img", body)
        self.assertNotIn("<script>", body)
        self.assertNotIn("private", body)
        self.assertIn("&lt;img", body)

    def test_installer_does_not_overwrite(self):
        path, created = self.root / "unit", []
        self.assertTrue(installer.put_once(path, b"first", created))
        self.assertFalse(installer.put_once(path, b"first", created))
        with self.assertRaises(ValueError):
            installer.put_once(path, b"second", created)
        self.assertEqual(path.read_bytes(), b"first")
        self.assertEqual(created, [path])

    def test_checksum_rejected_before_install(self):
        source = self.root / "source.py"
        source.write_bytes(b"not the dashboard")
        with self.assertRaises(ValueError):
            installer.install(source, "0" * 64)

    def test_install_and_rollback_only_touch_dashboard(self):
        source = self.root / "source.py"
        source.write_bytes(b"dashboard source")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        home = self.root / "home"
        home.mkdir()
        calls = []
        def fake_systemctl(*args, **kwargs):
            calls.append(args)
            return type("Result", (), {"stdout": ""})()
        with patch.object(installer.Path, "home", return_value=home), \
             patch.dict(os.environ, {"XDG_CONFIG_HOME": str(home / ".config")}), \
             patch.object(installer, "verify_runtime", return_value=home / "runtime"), \
             patch.object(installer, "systemctl", side_effect=fake_systemctl), \
             patch.object(installer, "wait_ready", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(RuntimeError):
                installer.install(source, digest)
        self.assertFalse((home / ".local/share/hybrid-worker/dashboard-v1/worker_dashboard.py").exists())
        self.assertFalse((home / ".config/systemd/user" / installer.UNIT).exists())
        self.assertTrue(any(c[:2] == ("disable", "--now") for c in calls))
        self.assertTrue(all("hybrid-worker.service" not in c for c in calls))

    def test_unit_arguments_are_quoted(self):
        self.assertEqual(installer.quote_arg('/tmp/a b'), '"/tmp/a b"')
        self.assertEqual(installer.quote_arg('a%$b'), '"a%%$$b"')
        with self.assertRaises(ValueError):
            installer.quote_arg("bad\npath")
        self.assertIn("NoNewPrivileges=true", installer.unit_text("/usr/bin/python3", "/a b.py", "/r"))

    def test_http_local_host_and_health(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        view = dash.collect(self.root, [MODEL], NOW)
        server.RequestHandlerClass = dash.handler_for(lambda: (view, "Ενεργός"), server.server_port)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        url = f"http://127.0.0.1:{server.server_port}"
        with opener.open(url + "/healthz") as r:
            self.assertTrue(json.load(r)["ready"])
        with opener.open(url + "/") as r:
            self.assertIn("Content-Security-Policy", r.headers)
            self.assertIn("Hybrid Worker", r.read().decode())
        with self.assertRaises(urllib.error.HTTPError) as err:
            opener.open(urllib.request.Request(url + "/", headers={"Host": "evil.example"}))
        self.assertEqual(err.exception.code, 403)

    def test_unavailable_data_returns_503(self):
        def unavailable():
            raise sqlite3.OperationalError("private path")
        server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        server.RequestHandlerClass = dash.handler_for(unavailable, server.server_port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with self.assertRaises(urllib.error.HTTPError) as err:
            opener.open(f"http://127.0.0.1:{server.server_port}/healthz")
        self.assertEqual(err.exception.code, 503)
        self.assertNotIn(b"private", err.exception.read())


if __name__ == "__main__":
    unittest.main()
