import json
import shutil
import subprocess
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import groq_transport as gt
import multi_models as mm


class GroqTransportTests(unittest.TestCase):
    def test_refuses_untrusted_urls_methods_and_keys(self):
        for url, key, body in [
            ("https://example.com", "gsk_test", None),
            (gt.CATALOG, "gsk_test", {}),
            (gt.CHAT, "gsk_test", None),
            (gt.CATALOG, "gsk_test\nheader = bad", None),
        ]:
            with self.assertRaises(ValueError):
                gt.request_json(url, key, body)

    def test_http_error_and_no_secret_in_arguments(self):
        result = subprocess.CompletedProcess([], 0, b"denied\n403", b"")
        with patch("groq_transport.subprocess.run", return_value=result) as run:
            with self.assertRaises(urllib.error.HTTPError) as err:
                gt.request_json(gt.CATALOG, "gsk_test")
        self.assertEqual(err.exception.code, 403)
        args, kwargs = run.call_args
        self.assertNotIn("gsk_test", " ".join(args[0]))
        self.assertIn(b"Bearer gsk_test", kwargs["input"])
        self.assertNotIn("--location", args[0])

    def test_network_failure_is_not_an_http_success(self):
        result = subprocess.CompletedProcess([], 7, b"", b"failure")
        with patch("groq_transport.subprocess.run", return_value=result):
            with self.assertRaises(urllib.error.URLError):
                gt.request_json(gt.CATALOG, "gsk_test")

    def test_router_uses_groq_transport(self):
        with patch("groq_transport.request_json", return_value={"data": []}) as request:
            self.assertEqual(mm.request_json(gt.CATALOG, "gsk_test"), {"data": []})
            request.assert_called_once_with(gt.CATALOG, "gsk_test", None)

    @unittest.skipUnless(shutil.which("curl"), "curl not installed")
    def test_real_curl_config_against_loopback(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                data = self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.headers["Authorization"], json.loads(data)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.handle_request, daemon=True)
        thread.start()
        real_run = subprocess.run

        def loopback(args, **kwargs):
            args = args[:]
            args[args.index("=https")] = "=http"
            args[-1] = "http://127.0.0.1:" + str(server.server_port) + "/"
            return real_run(args, **kwargs)

        body = {"messages": [{"content": 'Γεια "κόσμε"\nbackslash \\'}]}
        try:
            with patch("groq_transport.subprocess.run", side_effect=loopback):
                self.assertEqual(gt.request_json(gt.CHAT, "gsk_test", body), {"ok": True})
            self.assertEqual(seen, [("Bearer gsk_test", body)])
        finally:
            thread.join(timeout=3)
            server.server_close()


if __name__ == "__main__":
    unittest.main()
