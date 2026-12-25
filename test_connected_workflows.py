
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch, Mock
from pathlib import Path
from qa_eligibility import digest
from master_provision_cli import verify_independent
from gemini_smoke_transport import main
from systemd_upgrade import certified_deploy

class ConnectedWorkflowTests(unittest.TestCase):

    def test_gemini_cli_preview_no_network(self):
        with patch("sys.argv", [
            "gemini_smoke_transport",
            "--nonce", "a" * 32
        ]), patch("gemini_smoke_transport.live") as live:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(), 0)
            result = json.loads(out.getvalue())
            self.assertEqual(result["network_calls"], 0)
            live.assert_not_called()

    def test_gemini_cli_requires_approval(self):
        with patch("sys.argv", [
            "gemini_smoke_transport",
            "--nonce", "a" * 32,
            "--execute"
        ]), patch("gemini_smoke_transport.live") as live:
            with self.assertRaises(ValueError):
                main()
            live.assert_not_called()

    def test_independent_evidence_binding(self):
        task = {"task_id": "QBE-001",
                "commit": "a" * 40}
        report = {"review": "fixture"}
        trusted = {"QBE-001": {
            "status": "PASS",
            "full_acceptance_verified": True,
            "commit": task["commit"],
            "task_sha256": digest(task),
            "evidence_sha256": digest(report)
        }}
        self.assertTrue(
            verify_independent(report, task, trusted))
        self.assertFalse(
            verify_independent({}, task, trusted))
        self.assertFalse(
            verify_independent(report, task, {}))

    def test_partial_certification_rejected(self):
        task = {"task_id": "QBE-001",
                "commit": "a" * 40}
        report = {}
        trusted = {"QBE-001": {
            "status": "PASS",
            "full_acceptance_verified": False,
            "commit": task["commit"],
            "task_sha256": digest(task),
            "evidence_sha256": digest(report)
        }}
        self.assertFalse(
            verify_independent(report, task, trusted))

    def test_production_gate_blocks_systemd(self):
        service = Mock()
        with patch("final_complete_gate.inspect",
                   return_value={
                       "deployment_allowed": False,
                       "blockers": ["live certification"]
                   }):
            with self.assertRaises(ValueError):
                certified_deploy(
                    Path("."), Path("current"),
                    Path("candidate"), lambda p: None,
                    service)
        service.stop.assert_not_called()
        service.start.assert_not_called()
