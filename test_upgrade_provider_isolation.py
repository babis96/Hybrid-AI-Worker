import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing, ExitStack
from pathlib import Path
from unittest.mock import patch

import upgrade_provider_isolation as upgrade


class DirectUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.root = self.home / "repo"
        self.root.mkdir()
        self.git("init", "-b", "fixture")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.base = self.commit("base")
        self.git("update-ref", upgrade.REF, self.base)
        self.db = self.home / "backlog.db"
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE backlog(id TEXT PRIMARY KEY,state TEXT,result TEXT)")
            db.commit()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True,
                              text=True, capture_output=True).stdout.strip()

    def commit(self, name):
        (self.root / name).write_text(name)
        self.git("add", name)
        self.git("commit", "-m", name)
        return self.git("rev-parse", "HEAD")

    def receipt(self, task, state, result=None):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("INSERT OR REPLACE INTO backlog VALUES (?,?,?)",
                       (task, state, json.dumps(result) if result is not None else None))
            db.commit()

    def test_receipts_must_match_local_descendant(self):
        with patch.object(upgrade, "BASE", self.base):
            self.assertEqual(upgrade.queue_state(self.db, self.root), self.base)
            newer = self.commit("candidate")
            self.git("update-ref", upgrade.REF, newer)
            with self.assertRaisesRegex(ValueError, "reconciliation"):
                upgrade.queue_state(self.db, self.root)
            self.receipt("HW-SD-001", "PASS", {"status": "PASS", "commit": newer})
            self.assertEqual(upgrade.queue_state(self.db, self.root), newer)
            self.receipt("HW-SD-002", "PASS", {"status": "PASS", "commit": "f" * 40})
            with self.assertRaises(RuntimeError):
                upgrade.queue_state(self.db, self.root)

    def test_running_and_invalid_receipts_rejected(self):
        with patch.object(upgrade, "BASE", self.base):
            self.receipt("HW-SD-001", "RUNNING")
            with self.assertRaisesRegex(ValueError, "running"):
                upgrade.queue_state(self.db, self.root)
            self.receipt("HW-SD-001", "INTERRUPTED")
            with self.assertRaisesRegex(ValueError, "running"):
                upgrade.queue_state(self.db, self.root)
            self.receipt("HW-SD-001", "PASS", {"status": "PASS", "commit": 42})
            with self.assertRaisesRegex(ValueError, "receipt"):
                upgrade.queue_state(self.db, self.root)

    def test_private_files_and_backup(self):
        f = self.home / "secret"
        f.write_text("{}")
        f.chmod(0o600)
        self.assertEqual(upgrade.private_bytes(f), b"{}")
        f.chmod(0o644)
        with self.assertRaises(ValueError):
            upgrade.private_bytes(f)
        link = self.home / "link"
        link.symlink_to(f)
        with self.assertRaises(OSError):
            upgrade.private_bytes(link)
        copy = upgrade.backup(self.db)
        self.assertEqual(copy.stat().st_mode & 0o077, 0)
        with closing(upgrade.readonly(copy)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM backlog").fetchone(), (0,))

    def test_runtime_requires_clean_descendant(self):
        first = self.base
        newer = self.commit("candidate")
        with patch.object(upgrade, "FEATURE", first):
            upgrade.checkout(self.root, newer)
            (self.root / "candidate").write_text("dirty")
            with self.assertRaisesRegex(ValueError, "clean"):
                upgrade.checkout(self.root, newer)

    def test_design_preflight_checks_real_catalog_contract_bytes(self):
        runtime = Path(__file__).resolve().parent
        for name in ("self_development.json", "test_self_rate_contract.py", "test_self_wal_contract.py"):
            (self.root / name).write_bytes((runtime / name).read_bytes())
        self.git("add", ".")
        self.git("commit", "-m", "catalog")
        base = self.git("rev-parse", "HEAD")
        config = self.home / "config.json"
        config.write_text(json.dumps({"self_development_base": base}))
        upgrade.verify_design(runtime, sys.executable, self.root, config)
        (self.root / "test_self_rate_contract.py").write_text("# changed contract\n")
        self.git("add", ".")
        self.git("commit", "-m", "changed")
        config.write_text(json.dumps({"self_development_base": self.git("rev-parse", "HEAD")}))
        with self.assertRaises(RuntimeError):
            upgrade.verify_design(runtime, sys.executable, self.root, config)

    def exercise_switch(self, failure=None, changed=False):
        target = "a" * 40
        config = self.home / ".config/hybrid-worker"
        config.mkdir(parents=True)
        root = self.home / ".local/share/hybrid-worker/self-development" / self.base
        runtime = self.home / ".local/share/hybrid-worker/runtime-upgrade" / target
        config_file = config / "service-config.json"
        config_file.write_text(json.dumps({"self_development_base": self.base,
            "self_development_root": str(root), "free_only": True,
            "billing_disabled_confirmed": True, "self_development_enabled": True}))
        config_file.chmod(0o600)
        override = self.home / "override.conf"
        old_script = self.home / "old/orchestrator_service.py"
        state = {"started": False, "commands": [], "snapshots": 0}
        def cmd(args, **kw):
            state["commands"].append(args)
            if args[:3] == ["systemctl", "--user", "start"]:
                state["started"] = True
            if failure == "preflight" and args[0] == "node":
                raise RuntimeError("test failure")
            if failure == "design" and len(args) > 3 and "reviewed_specs" in args[3]:
                raise RuntimeError("test design failure")
            return ""
        def identify(*args):
            if state["started"]:
                if failure == "health":
                    raise ValueError("unhealthy")
                return runtime / "orchestrator_service.py", "/usr/bin/python3"
            return old_script, "/usr/bin/python3"
        def override_unit(*args):
            override.write_text("test override")
            return override, "test override"
        def snapshot(*args):
            state["snapshots"] += 1
            return (int(changed and state["snapshots"] > 1),)
        with ExitStack() as stack:
            for name, value in {
                "BASE": self.base, "identify": identify, "properties": lambda: {
                    "ExecStart": str(runtime / "orchestrator_service.py")},
                "command": cmd, "git": lambda *a: "" if "status" in a else self.base,
                "queue_state": lambda *a: None,
                "checkout": lambda *a: None, "unit_override": override_unit,
                "backup": lambda *a: None, "snapshot": snapshot,
            }.items():
                stack.enter_context(patch.object(upgrade, name, value))
            stack.enter_context(patch.object(Path, "home", return_value=self.home))
            stack.enter_context(patch.object(upgrade.time, "sleep"))
            if failure:
                with self.assertRaises((ValueError, RuntimeError)) as caught:
                    upgrade.install(target)
                if changed:
                    self.assertIn("manual reconciliation", str(caught.exception))
            else:
                self.assertEqual(upgrade.install(target), runtime)
        return state, override

    def test_successful_switch(self):
        state, override = self.exercise_switch()
        self.assertTrue(override.exists())
        self.assertIn(["systemctl", "--user", "stop", upgrade.UNIT], state["commands"])

    def test_preflight_failure_never_stops_service(self):
        state, override = self.exercise_switch("preflight")
        self.assertFalse(override.exists())
        self.assertFalse(any("stop" in x for x in state["commands"]))

    def test_design_failure_never_stops_service(self):
        state, override = self.exercise_switch("design")
        self.assertFalse(override.exists())
        self.assertFalse(any("stop" in x for x in state["commands"]))

    def test_health_failure_rolls_back_only_without_new_state(self):
        state, override = self.exercise_switch("health")
        self.assertFalse(override.exists())
        self.assertEqual(state["commands"][-1], ["systemctl", "--user", "start", upgrade.UNIT])

    def test_health_failure_with_new_state_keeps_service_stopped(self):
        state, override = self.exercise_switch("health", changed=True)
        self.assertTrue(override.exists())
        self.assertEqual(state["commands"][-1], ["systemctl", "--user", "stop", upgrade.UNIT])


if __name__ == "__main__":
    unittest.main()
