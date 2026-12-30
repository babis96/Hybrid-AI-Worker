"""Offline integration with the repository's real ledger and routing code."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import multi_models as models
from backlog import Backlog
from diagnose_api_admission import smoke_payload_size
from quota_reconciliation import reconcile
from unified_budget import open_budget
import worker_dashboard as dashboard


class RuntimeIntegrationTests(unittest.TestCase):
    def test_real_ledger_and_task_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            now = int(time.time())
            model = {
                "provider": "gemini", "model": "gemini-fixture", "group": "google",
                "mode": "free_tier", "verified_at": now - 60, "expires_at": now + 600,
                "zero_cost_confirmed": True, "enabled": True, "max_output_tokens": 4096,
                "units_per_call": 1, "max_input_bytes": 65536,
                "limits": {"requests_minute": 15, "requests_day": 20, "tokens_minute": 250000,
                           "tokens_day": 5000000, "units_day": 20},
            }
            cfg = {"free_only": True, "billing_disabled_confirmed": True}
            for name, value in {
                "multi-models.json": json.dumps({"version": 1, "models": [model]}),
                "gemini.key": "synthetic-not-a-real-key",
            }.items():
                (p / name).write_text(value)
                (p / name).chmod(0o600)
            allowed = models.load(p, cfg)
            self.assertEqual(len(allowed), 1)
            open_budget(p)
            reconcile(p, allowed)
            queue = Backlog(p / "service-backlog.db")
            queue.add("HW-SD-001", {})
            source = "VALUE = 1\n"
            digest = hashlib.sha256(source.encode()).hexdigest()
            payload = json.dumps({"objective": "Change VALUE", "files": [
                {"path": "sample.py", "source": source, "before_sha256": digest}]})
            response = json.dumps([{"path": "sample.py", "before_sha256": digest,
                                    "replacement": "VALUE = 2\n"}])
            with patch.object(models, "invoke", return_value=response):
                models.generate(p, cfg, "HW-SD-001", payload)
            with sqlite3.connect(p / "service-backlog.db") as db:
                db.execute("UPDATE backlog SET state='PASS' WHERE id='HW-SD-001'")
            view = dashboard.collect(p, allowed, payload_size=smoke_payload_size())
            self.assertEqual(view["today"], 1)
            self.assertEqual(view["total"], 1)
            self.assertEqual(view["models"][0]["valid"], 1)
            self.assertEqual(view["models"][0]["task_pass"], 1)
            self.assertEqual(view["attempts"][0][0], "HW-SD-001")


if __name__ == "__main__":
    unittest.main()
