import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import generic_gemini as gg
import gemini_transport as gt
from ledger import Ledger

class GeminiE2EIntegrationTests(unittest.TestCase):
    def _mock_opener(self, json_text, finish_reason="STOP"):
        resp = MagicMock()
        resp.read.return_value = json.dumps({
            "candidates": [{
                "finishReason": finish_reason,
                "content": {"parts": [{"text": json_text}]},
            }]
        }).encode("utf-8")
        cm = MagicMock()
        cm.__enter__.return_value = resp
        opener = MagicMock()
        opener.open.return_value = cm
        return opener

    def _select_provider(self, mode):
        if mode == "anchored":
            return gg.generate, True
        if mode == "patch":
            return gg.generate, False
        if mode == "transport":
            return gt.generate, None
        raise ValueError("unknown mode")

    @patch("generic_gemini.urllib.request.build_opener")
    def test_assignment_reservation_execution_persistence(self, build_opener):
        edits_json = json.dumps([{
            "path": "sample.py",
            "before_sha256": "0" * 64,
            "replacement": "x = 2\n",
        }])
        build_opener.return_value = self._mock_opener(edits_json)

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "worker.db"
            ledger = Ledger(db_path)
            task = {"task_id": "e2e-1", "nonce": "n-1", "revision": 1, "allowed_keys": ["result"]}

            token = ledger.reserve_budget(task, ai=True, token_bound=512)
            self.assertIsNotNone(token)

            provider_fn, anchored = self._select_provider("patch")
            payload = json.dumps({"objective": "update sample", "files": []})
            raw_out = provider_fn(
                payload,
                "test-key",
                free_confirmed=True,
                anchored=anchored,
                budget_db=db_path,
                budget_identity="e2e-1::n-1::1",
                token_bound=512,
            )
            parsed = json.loads(raw_out)
            self.assertEqual(parsed[0]["path"], "sample.py")

            outcome = {"status": "PROPOSED", "edits_count": len(parsed)}
            self.assertTrue(ledger.transition(task, token, "COMPLETE", outcome))
            stored = ledger.read(task)
            self.assertIsNotNone(stored)
            self.assertIn("COMPLETE", repr(stored))

    @patch("gemini_transport.urllib.request.build_opener")
    def test_transport_provider_e2e_with_quota(self, build_opener):
        build_opener.return_value = self._mock_opener('{"test:list":"pytest --collect-only"}')
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "worker.db"
            ledger = Ledger(db_path)
            task = {"task_id": "e2e-2", "nonce": "n-2", "revision": 1, "allowed_keys": ["result"]}
            token = ledger.reserve_budget(task, ai=True, token_bound=256)
            self.assertIsNotNone(token)

            provider_fn, _ = self._select_provider("transport")
            raw_out = provider_fn(
                "list tests",
                "test-key",
                free_confirmed=True,
                budget_db=db_path,
                budget_identity="e2e-2::n-2::1",
                token_bound=256,
            )
            self.assertEqual(json.loads(raw_out)["test:list"], "pytest --collect-only")
            self.assertTrue(ledger.transition(task, token, "COMPLETE", {"status": "PROPOSED"}))

    @patch("generic_gemini.urllib.request.build_opener")
    def test_quota_exhaustion_blocks_before_network_call(self, build_opener):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "worker.db"
            payload = json.dumps({"objective": "blocked"})
            with patch.object(gg, "reserve", return_value=False):
                with self.assertRaises(RuntimeError):
                    gg.generate(payload, "test-key", free_confirmed=True, budget_db=db_path, token_bound=128)
            build_opener.return_value.open.assert_not_called()