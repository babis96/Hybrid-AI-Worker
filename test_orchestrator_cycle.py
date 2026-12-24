import datetime, json, tempfile, unittest
from pathlib import Path
from orchestrator_service import run_service_cycle
from reliability_checkpoints import record_worker_heartbeat

class OrchestratorCycleTests(unittest.TestCase):
    def test_idle_cycles_advance_heartbeat_and_detect_stale(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td)
            r1 = run_service_cycle(cfg, {"daily_limit": 48}, tasks=[], service_state="active", quota_used=18, seq=1)
            r2 = run_service_cycle(cfg, {"daily_limit": 48}, tasks=[], service_state="active", quota_used=18, seq=2)
            self.assertEqual(r1["processed_count"], 0)
            self.assertEqual(r2["heartbeat_seq"], 2)
            ws = json.loads((cfg / "WORKER_STATUS.json").read_text(encoding="utf-8"))
            self.assertEqual(ws["latest"]["seq"], 2)
            self.assertTrue(ws["consecutive_certified"])

            old_ts = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
            ws["latest"]["ts"] = old_ts
            (cfg / "WORKER_STATUS.json").write_text(json.dumps(ws), encoding="utf-8")
            r3 = run_service_cycle(cfg, {"daily_limit": 48}, tasks=[], service_state="active", quota_used=18, seq=3)
            self.assertIsNotNone(r3["last_error"])
            self.assertTrue((cfg / "checkpoints" / "WORKER-HEARTBEAT.json").exists())

if __name__ == "__main__":
    unittest.main()
