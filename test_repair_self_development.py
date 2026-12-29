import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import repair_self_development as repair


class RepairTests(unittest.TestCase):
    def test_queue_info_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "queue.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE backlog (state TEXT)")
                c.execute("CREATE TABLE self_backoff (id TEXT)")
                c.execute("INSERT INTO backlog VALUES ('RUNNING')")
            self.assertEqual(repair.queue_info(db), (True, 1))

    def test_already_running_never_restarts(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            cfg = home / ".config/hybrid-worker"
            cfg.mkdir(parents=True)
            root = home / ".local/share/hybrid-worker/self-development" / repair.SHA
            root.mkdir(parents=True)
            for name in ("orchestrator_service.py", "self_queue.py", "self_development.py"):
                (root / name).write_bytes(b"fixture")
            f = cfg / "service-config.json"
            f.write_text(json.dumps({"self_development_base": repair.SHA,
                         "self_development_root": str(root), "free_only": True,
                         "billing_disabled_confirmed": True, "self_development_enabled": True}))
            f.chmod(0o600)
            p = {"LoadState": "loaded", "ActiveState": "active", "MainPID": "123",
                 "ExecStart": str(root / "orchestrator_service.py")}
            def command(args, **kw):
                self.assertEqual(args[0], "git")
                return repair.SHA
            with patch.object(repair.Path, "home", return_value=home), \
                 patch.object(repair, "cmd", side_effect=command), \
                 patch.object(repair, "props", return_value=p), \
                 patch.object(repair, "identity", return_value=True), \
                 patch.object(repair, "same_home", return_value=True), \
                 patch.object(repair, "queue_info", return_value=(True, 0)), \
                 patch.object(repair.subprocess, "run", return_value=SimpleNamespace(stdout=b"fixture")):
                repair.main()


if __name__ == "__main__":
    unittest.main()
