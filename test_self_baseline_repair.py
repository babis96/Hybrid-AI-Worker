import ast
from contextlib import closing, ExitStack
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import self_baseline_repair as repair
import self_baseline_requeue as queue

ROOT = Path(__file__).resolve().parent


class RecoveryTests(unittest.TestCase):
    def run_contract(self, task, source, extras=()):
        target, module, _ = repair.TARGETS[task]
        candidate = repair.make_candidate(task, source)
        name, contract, suite = repair.contract(task)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / target).write_bytes(candidate)
            (p / name).write_bytes(contract)
            for file, data in extras:
                (p / file).write_bytes(data)
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v",
                                     *suite["modules"], *[Path(f).stem for f, _ in extras]],
                                    cwd=d, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_budget_restores_missing_public_api(self):
        source = b"MAX_DAILY_CALLS = 450\ndef reserve_rate(c, identity, token_bound):\n    c.execute('CREATE TABLE IF NOT EXISTS api_rate(identity TEXT PRIMARY KEY)')\n    c.execute('INSERT INTO api_rate VALUES(?)', (identity,))\n    return True\n"
        self.run_contract("HW-SD-011", source)

    def test_gate_preserves_other_functions(self):
        source = b"def evaluate(a, b, c):\n    return {}\n\ndef other():\n    return 17\n"
        result = repair.make_candidate("HW-SD-012", source)
        ns = {}
        exec(compile(result, "fixture.py", "exec"), ns)
        self.assertEqual(ns["other"](), 17)
        self.run_contract("HW-SD-012", source)

    def test_registry_preserves_quota_behavior(self):
        source = (ROOT / "free_ai_registry.py").read_bytes()
        self.run_contract("HW-SD-014", source)

    def test_rejects_unexpected_sources(self):
        for task, source in (("HW-SD-011", b"def other(): pass\n"),
                             ("HW-SD-012", b"def other(): pass\n"),
                             ("HW-SD-014", b"class Other: pass\n")):
            with self.assertRaises(ValueError):
                repair.make_candidate(task, source)

    def test_requires_exact_failure_signatures(self):
        evidence = {"status": "FAIL", "exit_code": 1, "executed": 1,
                    "failed_tests": [], "error_tests": ["test_self_next_blank_identity"]}
        repair.check_baseline("HW-SD-011", evidence)
        for changed in (dict(evidence, executed=2), dict(evidence, error_tests=[]),
                        dict(evidence, status="PASS")):
            with self.assertRaises(ValueError):
                repair.check_baseline("HW-SD-011", changed)

    def test_requeue_atomic_and_preserves_history(self):
        head, base = "a" * 40, "b" * 40
        specs = [{"id": t, "file": v[0], "test": "test_self_" + t[-3:] + ".py"}
                 for t, v in repair.TARGETS.items()]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "queue.db"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE backlog(id TEXT PRIMARY KEY,state TEXT,payload TEXT,result TEXT,token TEXT)")
                db.execute("CREATE TABLE self_repair_history(id TEXT,attempt INTEGER,previous_result TEXT,PRIMARY KEY(id,attempt))")
                db.execute("INSERT INTO backlog VALUES(?,?,?,?,NULL)",
                           ("HW-SD-010", "PASS", "{}", json.dumps({"commit": head})))
                for spec in specs:
                    task = spec["id"]
                    payload = dict(lane="free-api", repository=queue.sd.REPOSITORY, files=[spec["file"]],
                                   self_task=task, parent=base, catalog_commit=base)
                    result = {"status": "FAIL", "reason": queue.REASONS[task]}
                    if task == "HW-SD-014":
                        result["candidate"] = {"status": "FAIL", "executed": 0}
                    db.execute("INSERT INTO backlog VALUES(?,?,?,?,NULL)",
                               (task, "FAIL", json.dumps(payload), json.dumps(result)))
                db.commit()
            def git(_root, *args, **kwargs):
                return subprocess.CompletedProcess(args, 0, stdout=(head + "\n").encode())
            with ExitStack() as stack:
                stack.enter_context(patch.object(queue.sd, "config", return_value=(Path(d), base)))
                stack.enter_context(patch.object(queue.sd, "git", side_effect=git))
                stack.enter_context(patch.object(queue.sd, "validate_catalog_ref"))
                stack.enter_context(patch.object(queue.sd, "reviewed_specs", return_value=specs))
                stack.enter_context(patch.object(queue, "resolve_parent", return_value=head))
                self.assertEqual(set(queue.requeue(path, {})), set(repair.TARGETS))
                self.assertEqual(queue.requeue(path, {}), [])
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM self_repair_history").fetchone()[0], 3)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM backlog WHERE state='PENDING'").fetchone()[0], 3)

    def test_failed_validation_does_not_change_queue(self):
        head = "a" * 40
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "queue.db"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE backlog(id TEXT PRIMARY KEY,state TEXT,payload TEXT,result TEXT,token TEXT)")
                db.execute("CREATE TABLE self_repair_history(id TEXT,attempt INTEGER,previous_result TEXT)")
                db.execute("INSERT INTO backlog VALUES('HW-SD-010','PASS','{}',?,NULL)",
                           (json.dumps({"commit": head}),))
                db.execute("INSERT INTO backlog VALUES('HW-SD-011','FAIL','{}',?,NULL)",
                           (json.dumps({"status": "FAIL", "reason": "unexpected"}),))
                db.commit()
            def git(_root, *args, **kwargs):
                return subprocess.CompletedProcess(args, 0, stdout=(head + "\n").encode())
            with patch.object(queue.sd, "config", return_value=(Path(d), head)), \
                 patch.object(queue.sd, "git", side_effect=git):
                with self.assertRaises(ValueError):
                    queue.requeue(path, {})
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM self_repair_history").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT state FROM backlog WHERE id='HW-SD-011'").fetchone()[0], "FAIL")


if __name__ == "__main__":
    unittest.main()
