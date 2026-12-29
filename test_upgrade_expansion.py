import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import multi_models as mm
import upgrade_expansion as upgrade
from test_multi_models import model
from unified_budget import export_legacy, open_budget


class UpgradeExpansionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p = Path(self.temp.name)

    def test_bad_arguments_do_not_touch_service(self):
        with patch.object(upgrade, "cmd", side_effect=AssertionError):
            for value in ("main", "../escape", upgrade.OLD):
                with self.assertRaises(ValueError):
                    upgrade.install(value)
            with self.assertRaises(ValueError):
                upgrade.install("a" * 40, slots=3)

    def test_private_atomic_write_and_backup(self):
        path = self.p / "service-config.json"
        path.write_bytes(b'{"x":1}')
        path.chmod(0o600)
        old = upgrade.private_bytes(path)
        saved = upgrade.backup(path, old)
        upgrade.atomic_write(path, b'{"x":2}')
        self.assertEqual(upgrade.private_bytes(path), b'{"x":2}')
        self.assertEqual(upgrade.private_bytes(saved), old)
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            upgrade.private_bytes(path)

    def test_idle_rejects_running_and_interrupted(self):
        path = self.p / "queue.db"
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE backlog(state TEXT)")
            db.execute("INSERT INTO backlog VALUES ('PENDING')")
            db.commit()
        upgrade.idle(path)
        for state in ("RUNNING", "INTERRUPTED"):
            with closing(sqlite3.connect(path)) as db:
                db.execute("UPDATE backlog SET state=?", (state,))
                db.commit()
            with self.assertRaises(ValueError):
                upgrade.idle(path)

    def test_rollback_preserves_new_and_old_reservations(self):
        m = model()
        old = mm.Budget(self.p / "multi-model-quota.db")
        self.assertTrue(old.reserve(m, "old", 3))
        new = open_budget(self.p)
        self.assertTrue(new.reserve(m, "new", 3, shared=True))
        new.outcome(m, True)
        export_legacy(self.p)
        old = mm.Budget(self.p / "multi-model-quota.db")
        self.assertTrue(old.reserve(m, "after-rollback", 3))
        migrated = open_budget(self.p)
        self.assertFalse(migrated.reserve(m, "new", 3))
        with closing(sqlite3.connect(self.p / "ledger.db")) as db:
            self.assertEqual({r[0] for r in db.execute("SELECT identity FROM reservations")},
                             {"old", "new", "after-rollback"})


if __name__ == "__main__":
    unittest.main()
