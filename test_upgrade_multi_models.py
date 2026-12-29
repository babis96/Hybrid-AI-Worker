import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import upgrade_multi_models as upgrade


class UpgradeTests(unittest.TestCase):
    def test_idle_rejects_running_and_interrupted(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "queue.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE backlog(state TEXT)")
                c.execute("INSERT INTO backlog VALUES ('PENDING')")
            upgrade.idle(db)
            for state in ("RUNNING", "INTERRUPTED"):
                with sqlite3.connect(db) as c:
                    c.execute("UPDATE backlog SET state=?", (state,))
                with self.assertRaises(ValueError):
                    upgrade.idle(db)

    def test_invalid_commit_never_calls_systemd(self):
        with patch.object(upgrade, "cmd", side_effect=AssertionError):
            for value in ("main", "../escape", upgrade.OLD, "a" * 39):
                with self.assertRaises(ValueError):
                    upgrade.install(value)

    def test_private_configuration_requires_private_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "config.json"
            p.write_text('{"free_only":true}')
            p.chmod(0o600)
            self.assertTrue(upgrade.private_config(p)["free_only"])
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                upgrade.private_config(p)

    def test_process_identity_requires_real_script_argument(self):
        self.assertFalse(upgrade.matches({"MainPID": "0"}, Path("/x/orchestrator_service.py")))
        self.assertFalse(upgrade.matches({"MainPID": str(os.getpid())}, Path("/x/orchestrator_service.py")))


if __name__ == "__main__":
    unittest.main()
