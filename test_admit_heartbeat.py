import contextlib, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import orchestrator_service as svc

class AdmitHeartbeatTests(unittest.TestCase):
    def test_main_wires_admit_heartbeat_and_stops_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_dir = Path(td)
            cfg = {
                "free_only": True,
                "billing_disabled_confirmed": True,
                "github_delivery_enabled": False,
                "daily_limit": 48,
                "tasks": [],
            }
            class DummyBacklog:
                def __init__(self, path): self.path = path
                def completed(self): return []
                def add_task(self, tid, row): pass
            class DummyOrch:
                def __init__(self, *a, **kw): pass
                def serve(self, stop, admit=None):
                    if admit:
                        admit()
                        admit()
                    stop.set()
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(svc, "private_dir", return_value=cfg_dir))
                stack.enter_context(mock.patch.object(svc, "private_read", return_value=json.dumps(cfg)))
                stack.enter_context(mock.patch.object(svc, "ParallelBacklog", DummyBacklog))
                stack.enter_context(mock.patch.object(svc, "Orchestrator", DummyOrch))
                svc.main()
            ws_path = cfg_dir / "WORKER_STATUS.json"
            self.assertTrue(ws_path.exists())
            ws = json.loads(ws_path.read_text(encoding="utf-8"))
            self.assertEqual(ws["latest"]["seq"], 3)
            self.assertEqual(ws["heartbeat_count"], 3)
            self.assertTrue(ws["consecutive_certified"])

if __name__ == "__main__":
    unittest.main()
