import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import sys
from types import SimpleNamespace
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import self_development as sd
from generic_executor import summarize
from parallel_backlog import ParallelBacklog

HERE = Path(__file__).parent

class SelfDevelopmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        sd.git(self.root, "init", "-b", "fixture")
        for name in ("shared_budget.py", "backlog.py", "self_development.json", "test_self_rate_contract.py", "test_self_wal_contract.py"):
            (self.root / name).write_bytes((HERE / name).read_bytes())
        sd.git(self.root, "add", ".")
        sd.git(self.root, "commit", "-m", "fixture")
        self.base = sd.git(self.root, "rev-parse", "HEAD").stdout.decode().strip()
        self.cfg = {"self_development_enabled": True, "self_development_base": self.base,
                    "self_development_root": str(self.root)}
        self.queue = ParallelBacklog(self.root / "queue.db")

    @staticmethod
    def fixture_runner(inv, suite, changes=None):
        # Only used with the deterministic fixture provider below, never with model output.
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for name, data in inv.items():
                (p / name).write_bytes((changes or {}).get(name, data))
            r = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", *suite["modules"]],
                               cwd=d, capture_output=True, timeout=15)
            return summarize(r.stdout + r.stderr, r.returncode, suite["expected"])

    @staticmethod
    def fixture_provider(p, cfg, task_id, payload):
        item = json.loads(payload)["files"][0]
        source = item["source"]
        if task_id == "HW-SD-001":
            old = "    now=time.time()"
            new = "    if c.execute('SELECT 1 FROM api_rate WHERE identity=?',(identity,)).fetchone(): return False\n" + old
        else:
            old = "        c.execute('PRAGMA synchronous=FULL')"
            new = "        c.execute('PRAGMA journal_mode=WAL')\n" + old
        if source.count(old) != 1:
            raise ValueError("fixture anchor")
        return json.dumps([{"path": item["path"], "before_sha256": item["before_sha256"],
                            "replacement": source.replace(old, new, 1)}])

    def test_two_real_git_commits_and_tests(self):
        with patch.object(sd, "eligible", return_value=["gemini"]):
            for expected in ("HW-SD-001", "HW-SD-002"):
                sd.admit(self.queue, self.root, self.cfg)
                task_id, row, token = self.queue.claim_lane("free-api")
                self.assertEqual(task_id, expected)
                result = sd.run_task(self.root, self.cfg, task_id, row,
                                     self.fixture_provider, self.fixture_runner)
                self.assertEqual(result["status"], "PASS")
                self.assertTrue(self.queue.finish(task_id, token, result))
            sd.admit(self.queue, self.root, self.cfg)
        self.assertIsNone(self.queue.claim_lane("free-api"))
        self.assertEqual(sd.git(self.root, "rev-parse", "HEAD").stdout.decode().strip(), self.base)
        head = sd.ref_head(self.root, self.base)
        self.assertNotEqual(head, self.base)
        self.assertIn(b"PRAGMA journal_mode=WAL", sd.read_files(self.root, head, ["backlog.py"])["backlog.py"])

    def test_no_provider_no_admission(self):
        with patch.object(sd, "eligible", return_value=[]):
            sd.admit(self.queue, self.root, self.cfg)
        self.assertIsNone(self.queue.claim_lane("free-api"))

    def test_failed_task_does_not_block_independent_reviewed_work(self):
        first = {"lane": "free-api", "repository": sd.REPOSITORY,
                 "files": ["shared_budget.py"], "self_task": "HW-SD-001"}
        self.queue.add_task("HW-SD-001", first)
        task, _, token = self.queue.claim_lane("free-api")
        self.queue.finish(task, token, {"status": "FAIL", "reason": "candidate tests failed"})
        spec = {"id": "HW-SD-003", "file": "backlog.py", "test": "test_self_fixture.py",
                "depends": [], "objective": "Fixture", "expected": 1, "failure": "test_fixture"}
        with patch.object(sd, "eligible", return_value=["gemini"]), \
             patch.object(sd, "reviewed_specs", return_value=[spec]):
            sd.admit(self.queue, self.root, self.cfg)
        self.assertEqual(self.queue.claim_lane("free-api")[0], "HW-SD-003")

    def test_interrupted_self_task_blocks_new_admission(self):
        first = {"lane": "free-api", "repository": sd.REPOSITORY,
                 "files": ["shared_budget.py"], "self_task": "HW-SD-001"}
        self.queue.add_task("HW-SD-001", first)
        task, _, _ = self.queue.claim_lane("free-api")
        self.queue.quarantine(task)
        with patch.object(sd, "eligible", return_value=["gemini"]), \
             patch.object(sd, "reviewed_specs") as catalog:
            sd.admit(self.queue, self.root, self.cfg)
            catalog.assert_not_called()

    def test_stale_task_rejected(self):
        with patch.object(sd, "eligible", return_value=["gemini"]):
            sd.admit(self.queue, self.root, self.cfg)
        task_id, row, _ = self.queue.claim_lane("free-api")
        row["files"] = ["oauth_transport.py"]
        with self.assertRaises(ValueError):
            sd.run_task(self.root, self.cfg, task_id, row, self.fixture_provider, self.fixture_runner)

    def test_failed_candidate_never_moves_ref(self):
        with patch.object(sd, "eligible", return_value=["gemini"]):
            sd.admit(self.queue, self.root, self.cfg)
        task_id, row, _ = self.queue.claim_lane("free-api")
        def reject(inv, suite, changes=None):
            if changes:
                return {"status": "FAIL", "executed": 2, "exit_code": 1}
            return self.fixture_runner(inv, suite)
        result = sd.run_task(self.root, self.cfg, task_id, row, self.fixture_provider, reject)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(sd.ref_head(self.root, self.base), self.base)

    def test_wal_repair_runs_additional_regressions_and_commits(self):
        with patch.object(sd, "eligible", return_value=["gemini"]):
            sd.admit(self.queue, self.root, self.cfg)
            task, row, token = self.queue.claim_lane("free-api")
            result = sd.run_task(self.root, self.cfg, task, row, self.fixture_provider, self.fixture_runner)
            self.assertTrue(self.queue.finish(task, token, result))
            sd.admit(self.queue, self.root, self.cfg)
            task, row, _ = self.queue.claim_lane("free-api")
        def no_model(*args):
            self.fail("deterministic repair must not call a model")
        result = sd.run_task(self.root, dict(self.cfg, _self_repair=2), task, row,
                             no_model, self.fixture_runner)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["extra"]["executed"], 4)
        self.assertIn(b"PRAGMA journal_mode=WAL", sd.read_files(
            self.root, result["commit"], ["backlog.py"])["backlog.py"])

    def test_log_keeps_old_markers_compatible_and_separates_repair(self):
        first = {"status": "PASS", "commit": "a" * 40,
                 "candidate": {"status": "PASS", "executed": 2, "failed_tests": [], "error_tests": []}}
        repaired = {"status": "PASS", "commit": "b" * 40, "repair_attempt": 2,
                    "extra": {"status": "PASS", "executed": 4, "failed_tests": [], "error_tests": []}}
        lines = {"HW_SELF_RESULT:HW-SD-001": "HW_SELF_RESULT:HW-SD-001 " + json.dumps(
            {"status": "PASS", "commit": "a" * 40, "candidate": {"status": "PASS", "executed": 2}},
            sort_keys=True)}
        def ensure(channel, marker, line):
            self.assertEqual(lines.setdefault(marker, line), line)
        store = SimpleNamespace(ensure_line=ensure)
        queue = SimpleNamespace(completed=lambda: [("HW-SD-001", first), ("HW-SD-002", repaired)],
                                self_waiting=lambda: [])
        with patch.dict(sys.modules, {"scheduled_doc": SimpleNamespace(connect=lambda p: store)}):
            sd.publish_results(queue, self.root, {"self_log_enabled": True}, set())
        self.assertIn("HW_SELF_RESULT:HW-SD-002:REPAIR2", lines)

    def test_skipped_or_expected_failure_never_passes(self):
        for suffix in (b"OK (skipped=1)\n", b"OK (expected failures=1)\n"):
            self.assertEqual(summarize(b"Ran 1 test in 0.1s\n" + suffix, 0, 1)["status"], "FAIL")

    def test_catalog_accepts_only_append_only_tasks_and_new_tests(self):
        catalog = self.root / "self_development.json"
        tasks = json.loads(catalog.read_text())
        tasks.append({"id": "HW-SD-003", "objective": "Fixture objective",
                      "file": "backlog.py", "test": "test_self_fixture.py",
                      "expected": 1, "failure": "test_fixture", "depends": ["HW-SD-002"]})
        catalog.write_text(json.dumps(tasks))
        (self.root / "test_self_fixture.py").write_text("import unittest\n")
        sd.git(self.root, "add", "self_development.json", "test_self_fixture.py")
        sd.git(self.root, "commit", "-m", "catalog append")
        candidate = sd.git(self.root, "rev-parse", "HEAD").stdout.decode().strip()
        self.assertEqual(len(sd.validate_catalog_ref(self.root, self.base, candidate)), 3)
        tasks[0]["objective"] = "Changed old task"
        catalog.write_text(json.dumps(tasks))
        sd.git(self.root, "add", "self_development.json")
        sd.git(self.root, "commit", "-m", "invalid catalog")
        invalid = sd.git(self.root, "rev-parse", "HEAD").stdout.decode().strip()
        with self.assertRaises(ValueError):
            sd.validate_catalog_ref(self.root, self.base, invalid)

    def test_catalog_rejects_non_test_code_changes(self):
        (self.root / "backlog.py").write_text("changed")
        sd.git(self.root, "add", "backlog.py")
        sd.git(self.root, "commit", "-m", "invalid change")
        candidate = sd.git(self.root, "rev-parse", "HEAD").stdout.decode().strip()
        with self.assertRaises(ValueError):
            sd.validate_catalog_ref(self.root, self.base, candidate)

if __name__ == "__main__":
    unittest.main()
