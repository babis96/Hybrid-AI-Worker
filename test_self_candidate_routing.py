"""Exercise bounded candidate recovery with real local Git and unittest."""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import self_development as worker


class CandidateRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        worker.git(self.root, "init", "-b", "fixture")
        (self.root / "shared_budget.py").write_text("VALUE = 0\n")
        (self.root / "test_self_fixture.py").write_text(
            "import unittest\nfrom shared_budget import VALUE\n"
            "class Contract(unittest.TestCase):\n"
            "    def test_value(self): self.assertEqual(VALUE, 1)\n")
        spec = {"id": "HW-SD-001", "objective": "Set VALUE to one.",
                "file": "shared_budget.py", "test": "test_self_fixture.py",
                "expected": 1, "failure": "test_value", "depends": []}
        (self.root / "self_development.json").write_text(json.dumps([spec]))
        worker.git(self.root, "add", ".")
        worker.git(self.root, "commit", "-m", "fixture")
        self.base = worker.git(self.root, "rev-parse", "HEAD").stdout.decode().strip()
        self.cfg = {"self_development_enabled": True, "self_design_enabled": False,
                    "self_development_root": str(self.root), "self_development_base": self.base}
        self.row = {"lane": "free-api", "repository": worker.REPOSITORY, "files": ["shared_budget.py"],
                    "self_task": "HW-SD-001", "parent": self.base, "catalog_commit": self.base}
        self.calls = []

    @staticmethod
    def runner(inventory, suite, changes=None):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for path, data in inventory.items():
                (root / path).write_bytes((changes or {}).get(path, data))
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", *suite["modules"]],
                                    cwd=root, env={"PATH": os.defpath}, capture_output=True, timeout=15)
        output = result.stdout + result.stderr
        count = re.search(rb"^Ran (\d+) tests? in ", output, re.M)
        failures = [v.decode() for v in re.findall(rb"^FAIL: ([A-Za-z0-9_.]+)", output, re.M)]
        errors = [v.decode() for v in re.findall(rb"^ERROR: ([A-Za-z0-9_.]+)", output, re.M)]
        executed = int(count.group(1)) if count else 0
        status = "PASS" if result.returncode == 0 and executed == suite["expected"] else "FAIL"
        return dict(status=status, executed=executed, exit_code=result.returncode, failed_tests=failures,
                    error_tests=errors, output_sha256=hashlib.sha256(output).hexdigest(),
                    evidence_trust="process-reported")

    def provider(self, values):
        def generate(p, cfg, task_id, payload):
            data = json.loads(payload)
            item = data["files"][0]
            n = len(self.calls)
            self.calls.append(data)
            selected = {"provider": "p" + str(n), "model": "fixture"}
            cfg["_dispatch_budget"].record(selected)
            cfg["_dispatch_budget"].defer_outcome(selected)
            return json.dumps([{"path": item["path"], "before_sha256": item["before_sha256"],
                                "replacement": "VALUE = " + str(values[n]) + "\n"}])
        return generate

    def test_failed_candidate_uses_next_model_and_only_passing_code_is_promoted(self):
        result = worker.run_task(self.root, self.cfg, "HW-SD-001", self.row, self.provider([2, 1]), self.runner)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual([x["status"] for x in result["candidate_attempts"]], ["FAIL", "PASS"])
        self.assertNotIn("feedback", self.calls[0])
        self.assertIn("feedback", self.calls[1])
        self.assertEqual((self.root / "shared_budget.py").read_text(), "VALUE = 0\n")
        self.assertEqual(worker.read_files(self.root, result["commit"], ["shared_budget.py"])["shared_budget.py"],
                         b"VALUE = 1\n")

    def test_all_failed_candidates_never_promote(self):
        result = worker.run_task(self.root, self.cfg, "HW-SD-001", self.row,
                                 self.provider([2, 3, 4, 5, 6, 7, 8, 9]), self.runner)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(result["candidate_attempts"]), 8)
        self.assertEqual(worker.ref_head(self.root, self.base), self.base)

    def test_model_health_reflects_contract_results(self):
        result = worker.run_task(self.root, self.cfg, "HW-SD-001", self.row, self.provider([2, 1]), self.runner)
        self.assertEqual(result["status"], "PASS")
        db = sqlite3.connect(self.root / "ledger.db")
        try:
            rows = db.execute("SELECT provider,ok,failed FROM model_health ORDER BY provider").fetchall()
        finally:
            db.close()
        self.assertEqual(rows, [("p0", 0, 1), ("p1", 1, 0)])

    def test_incomplete_evidence_does_not_trigger_another_model(self):
        def incomplete(inventory, suite, changes=None):
            evidence = self.runner(inventory, suite, changes)
            if changes:
                evidence["executed"] = 0
            return evidence
        result = worker.run_task(self.root, self.cfg, "HW-SD-001", self.row, self.provider([2, 1]), incomplete)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(worker.ref_head(self.root, self.base), self.base)

    def test_capacity_exhaustion_preserves_failed_evidence(self):
        def exhausted(p, cfg, task_id, payload):
            if self.calls:
                raise RuntimeError("free provider capacity exhausted")
            return self.provider([2])(p, cfg, task_id, payload)
        result = worker.run_task(self.root, self.cfg, "HW-SD-001", self.row, exhausted, self.runner)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["candidate"]["status"], "FAIL")
        self.assertEqual(worker.ref_head(self.root, self.base), self.base)


if __name__ == "__main__":
    unittest.main()
