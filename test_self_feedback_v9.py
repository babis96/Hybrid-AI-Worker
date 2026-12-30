"""Regression tests for bounded candidate feedback in self-development."""
import json
from contextlib import closing
import sqlite3
import unittest

import self_development as worker
import test_self_candidate_routing as fixtures


class SelfFeedbackTests(unittest.TestCase):
    def test_only_safe_names_and_bounded_candidate(self):
        patch = [{"path": "module.py", "replacement": "VALUE = 2\n"}]
        evidence = {"failed_tests": ["test_value", "private token", "test_" + "x" * 100],
                    "output": "private token"}
        result = worker.retry_feedback(patch, evidence)
        self.assertEqual(result["failed_tests"], ["test_value"])
        self.assertEqual(result["previous_candidate"], patch)
        self.assertNotIn("private token", json.dumps(result))
        self.assertEqual(len(result["patch_sha256"]), 64)

    def test_large_candidate_is_omitted(self):
        result = worker.retry_feedback([{"replacement": "x" * 40000}], {"failed_tests": []})
        self.assertNotIn("previous_candidate", result)
        self.assertEqual(result["failed_tests"], [])

    def test_next_model_receives_previous_failure_without_persisting_source(self):
        fixture = fixtures.CandidateRoutingTests("test_failed_candidate_uses_next_model_and_only_passing_code_is_promoted")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        result = worker.run_task(fixture.root, fixture.cfg, "HW-SD-001", fixture.row,
                                 fixture.provider([2, 1]), fixture.runner)
        self.assertEqual(result["status"], "PASS")
        feedback = fixture.calls[1]["feedback"]
        self.assertIn("test_value", feedback["failed_tests"])
        self.assertEqual(feedback["previous_candidate"][0]["replacement"], "VALUE = 2\n")
        self.assertNotIn("previous_candidate", json.dumps(result["candidate_attempts"]))

    def test_passing_new_contract_cannot_break_an_installed_contract(self):
        fixture = fixtures.CandidateRoutingTests("test_failed_candidate_uses_next_model_and_only_passing_code_is_promoted")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        catalog = json.loads((fixture.root / "self_development.json").read_text())
        catalog.append({"id": "HW-SD-002", "objective": "Set VALUE to at least one.",
                        "file": "shared_budget.py", "test": "test_self_second.py", "expected": 1,
                        "failure": "test_at_least_one", "depends": ["HW-SD-001"]})
        (fixture.root / "self_development.json").write_text(json.dumps(catalog))
        (fixture.root / "test_self_second.py").write_text(
            "import unittest\nfrom shared_budget import VALUE\n"
            "class Contract(unittest.TestCase):\n"
            "    def test_at_least_one(self): self.assertGreaterEqual(VALUE, 1)\n")
        worker.git(fixture.root, "add", ".")
        worker.git(fixture.root, "commit", "-m", "second contract")
        base = worker.git(fixture.root, "rev-parse", "HEAD").stdout.decode().strip()
        fixture.cfg["self_development_base"] = base
        row = dict(fixture.row, self_task="HW-SD-002", parent=base, catalog_commit=base)
        result = worker.run_task(fixture.root, fixture.cfg, "HW-SD-002", row,
                                 fixture.provider([2]), fixture.runner)
        self.assertEqual(result["candidate"]["status"], "PASS")
        self.assertEqual(result["regression"]["status"], "FAIL")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(worker.ref_head(fixture.root, base), base)
        with closing(sqlite3.connect(fixture.root / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT ok,failed FROM model_health").fetchall(), [(0, 1)])


if __name__ == "__main__":
    unittest.main()
