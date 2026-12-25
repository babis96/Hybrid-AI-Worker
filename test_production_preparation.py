
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from production_admission import require_admission
from master_local_provision import completed
from gemini_live_smoke import plan, execute
from qa_eligibility import digest

class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        cfg = self.root / "service-config.json"
        cfg.write_text(json.dumps({
            "free_only": True,
            "billing_disabled_confirmed": True,
            "github_delivery_enabled": False,
            "daily_limit": 1
        }))
        cfg.chmod(0o600)
        self.proposal = plan("a" * 32)
        self.confirmation = "APPROVE " + digest(self.proposal)

    def test_maintenance(self):
        require_admission(self.root)
        (self.root / "maintenance.lock").touch()
        with self.assertRaises(RuntimeError):
            require_admission(self.root)

    def test_completed_real_queue(self):
        with closing(sqlite3.connect(
                self.root / "service-backlog.db")) as c:
            c.execute("CREATE TABLE backlog(id TEXT,state TEXT)")
            c.executemany("INSERT INTO backlog VALUES (?,?)",
                          [("A","PASS"),("B","FAIL"),("C","RUNNING")])
            c.commit()
        self.assertEqual(completed(self.root), {"A"})

    def test_smoke_approval(self):
        with self.assertRaises(ValueError):
            execute(self.root, self.proposal, "INVALID",
                    lambda p: self.fail("unexpected provider"))

    def test_smoke_roundtrip(self):
        calls = []
        def provider(prompt):
            calls.append(prompt)
            return "3973"
        result = execute(self.root, self.proposal,
                         self.confirmation, provider)
        self.assertEqual(result["status"], "PASS")
        with self.assertRaises(ValueError):
            execute(self.root, self.proposal,
                    self.confirmation, provider)
        self.assertEqual(len(calls), 1)

    def test_smoke_quota(self):
        execute(self.root, self.proposal,
                self.confirmation, lambda p: "3973")
        other = plan("b" * 32)
        with self.assertRaises(ValueError):
            execute(self.root, other,
                    "APPROVE " + digest(other),
                    lambda p: self.fail("quota bypass"))

    def test_smoke_wrong_answer(self):
        result = execute(self.root, self.proposal,
                         self.confirmation, lambda p: "0")
        self.assertEqual(result["status"], "FAIL")
