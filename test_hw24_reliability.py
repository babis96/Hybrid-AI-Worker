import multiprocessing, sqlite3, tempfile, unittest
from pathlib import Path
from reliability_checkpoints import write_checkpoint, record_worker_heartbeat, check_heartbeat_health, classify_failure
from shared_budget import reserve

def _worker_reserve(db_path, ident, limit):
    return reserve(db_path, ident, daily_limit=limit)

class HW24ReliabilityTests(unittest.TestCase):
    def test_shared_budget_cap_and_no_paid_override(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "ledger.db"
            with self.assertRaises(ValueError):
                reserve(db, "id-over", daily_limit=501)
            ok = reserve(db, "id-1", daily_limit=48)
            self.assertTrue(ok)
            dup = reserve(db, "id-1", daily_limit=48)
            self.assertFalse(dup)

    def test_multiprocessing_ledger_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "ledger.db"
            args = [(str(db), f"mp-{i}", 48) for i in range(6)]
            with multiprocessing.get_context("spawn").Pool(2) as pool:
                res = pool.starmap(_worker_reserve, args)
            self.assertEqual(sum(1 for x in res if x), 6)

    def test_heartbeat_stale_and_classification(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td)
            record_worker_heartbeat(cfg, 1, "active", 18, 48)
            record_worker_heartbeat(cfg, 2, "active", 18, 48)
            h = check_heartbeat_health(cfg, max_age_sec=3600)
            self.assertTrue(h["healthy"])
            cp = write_checkpoint(cfg, "HW-REL-002", "api_request", "FAIL", {"reason": "not 'dict'"})
            self.assertEqual(classify_failure("not 'dict'"), "infrastructure_failure")
            self.assertTrue(cp.exists())

if __name__ == "__main__":
    unittest.main()
