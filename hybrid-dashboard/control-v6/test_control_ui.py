import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import dashboard_ui as ui
import control_view
import worker_control as ctl
from self_queue import SelfQueue


class ControlUI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "queue.db"
        self.q = SelfQueue(self.path)
        self.q.add_task("A", dict(lane="free-api", repository="repo", files=["a.py"], self_task="A"))
        def state():
            s = ctl.snapshot(self.path)
            s.update(models=[("groq", "test")], catalog={"HW-SD-001":{"objective":"<script>x</script>"}},
                     catalog_available=True, self_enabled=True, maximum=2)
            return s
        def change(r):
            return ctl.apply(self.path, r, {("groq","test")}, {"HW-SD-001":{}}, 2, True)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: None)
        port = self.server.server_address[1]
        self.server.RequestHandlerClass = ui.handler_for(lambda: ({}, ""), port, Path(__file__).parent, state, change)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{port}"
        self.opener = build_opener(ProxyHandler({}))

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.tmp.cleanup()

    def fetch(self, path, headers=None, data=None):
        try:
            with self.opener.open(Request(self.base + path, data=data, headers=headers or {}), timeout=5) as r:
                return r.status, r.read().decode()
        except HTTPError as e:
            return e.code, e.read().decode()

    def test_render_escaping_and_host(self):
        status, page = self.fetch("/manage")
        self.assertEqual(status, 200)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", page)
        self.assertIn("task.cancel", page)
        self.assertEqual(self.fetch("/manage", {"Host":"evil.example"})[0], 403)

    def test_csrf_origin_json_and_conflict(self):
        _, page = self.fetch("/manage")
        token = re.search(r'name="csrf-token" content="([^"]+)"', page)[1]
        request = dict(request_id="a"*32, revision=0, action="dispatch.pause", target=None, value=None)
        headers = {"Content-Type":"application/json", "Origin":self.base, "X-CSRF-Token":token}
        data = json.dumps(request).encode()
        self.assertEqual(self.fetch("/api/control", {"Content-Type":"application/json"}, data)[0], 403)
        self.assertEqual(self.fetch("/api/control", dict(headers, Origin="http://evil.example"), data)[0], 403)
        self.assertEqual(self.fetch("/api/control", dict(headers, **{"Sec-Fetch-Site":"cross-site"}), data)[0], 403)
        self.assertEqual(self.fetch("/api/control", headers, b"{" * 8193)[0], 400)
        self.assertEqual(self.fetch("/api/control", headers, b'{"a":1,"a":2}')[0], 400)
        self.assertEqual(self.fetch("/api/control", headers, data)[0], 200)
        self.assertEqual(self.fetch("/api/control", headers, data)[0], 200)
        request["request_id"] = "b"*32
        self.assertEqual(self.fetch("/api/control", headers, json.dumps(request).encode())[0], 409)
        self.assertTrue(ctl.snapshot(self.path)["dispatch_paused"])
