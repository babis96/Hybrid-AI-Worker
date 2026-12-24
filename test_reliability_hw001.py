import json, pathlib, tempfile, unittest
from reliability_checkpoints import classify_failure, write_checkpoint, record_worker_heartbeat

class ReliabilityHW001Tests(unittest.TestCase):
    def test_failure_classification(self):
        self.assertEqual(classify_failure("interrupted_no_artifact"), "infrastructure_failure")
        self.assertEqual(classify_failure("repeated patch"), "model_failure")
        self.assertEqual(classify_failure("assertion failed"), "qa_failure")

    def test_atomic_checkpoint_and_two_heartbeats(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td)
            cp = write_checkpoint(p, "HW-TEST-1", "acceptance", "PASS", {"exit_code": 0})
            data = json.loads(cp.read_text(encoding="utf-8"))
            self.assertEqual(data["stages"]["acceptance"]["status"], "PASS")
            record_worker_heartbeat(p, 1, "active", 16, 24)
            ws = record_worker_heartbeat(p, 2, "active", 16, 24)
            self.assertTrue(ws["consecutive_certified"])
            self.assertEqual(ws["heartbeat_count"], 2)

if __name__ == "__main__":
    unittest.main()
