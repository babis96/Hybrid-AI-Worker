
import io
import json
import unittest
from unittest.mock import Mock
from pathlib import Path
from systemd_upgrade import Systemd, run
from gemini_smoke_transport import transport, PROMPT, URL, live
from master_provision_cli import provision
from qa_eligibility import eligibility
from qa_live_review import PIN, REPO

class ConnectionTests(unittest.TestCase):

    def test_systemd_stop(self):
        runner = Mock()
        runner.return_value.stdout = "0"
        service = Systemd(runner)
        service.stop()
        self.assertEqual(
            runner.call_args_list[0].args[0],
            ["systemctl", "--user", "stop",
             "hybrid-worker.service"])

    def test_systemd_reject_live_pid(self):
        runner = Mock()
        runner.return_value.stdout = "123"
        with self.assertRaises(RuntimeError):
            Systemd(runner).stop()

    def test_uncertified_upgrade_blocked(self):
        service = Mock()
        with self.assertRaises(ValueError):
            run(Path("."), Path("current"),
                Path("candidate"), lambda p: None,
                lambda: False, service)
        service.stop.assert_not_called()

    def test_real_transport_request(self):
        opener = Mock()
        response = {
            "candidates": [{
                "finishReason": "STOP",
                "content": {
                    "parts": [{"text": "3973"}]
                }
            }]
        }
        opener.open.return_value = io.BytesIO(
            json.dumps(response).encode())
        self.assertEqual(
            transport(PROMPT, "fixture-key", opener),
            "3973")
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(
            json.loads(request.data)["contents"][0]
            ["parts"][0]["text"], PROMPT)

    def test_private_prompt_rejected(self):
        opener = Mock()
        with self.assertRaises(ValueError):
            transport("private source", "fixture-key", opener)
        opener.open.assert_not_called()

    def test_truncated_response(self):
        opener = Mock()
        opener.open.return_value = io.BytesIO(b"x" * 32769)
        with self.assertRaises(ValueError):
            transport(PROMPT, "fixture-key", opener)

    def test_unverified_billing(self):
        with self.assertRaises(ValueError):
            live(Path("."), {}, "", False)

    def test_unknown_suite_rejected(self):
        candidate = {"status": "UNVERIFIED",
                     "dependencies": []}
        scope = {"full_acceptance_verified": True,
                 "suite": "unknown"}
        self.assertEqual(
            eligibility(candidate, set(), scope),
            "unsupported scope")

    def test_unpinned_provision_rejected(self):
        item = {"task": {"repository": REPO,
                         "commit": "0" * 40}}
        verifier = Mock()
        with self.assertRaises(ValueError):
            provision(Path("."), "", item,
                      Path("missing"), "", verifier)
        verifier.assert_not_called()
