import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("control_installer", Path(__file__).with_name("install_worker_reliability_v7.py"))
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallerTests(unittest.TestCase):
    def test_override_follows_existing_dropins_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "worker.service.d"
            folder.mkdir()
            (folder / "zzzzzzzzzzzzzz.conf").write_text("old")
            path = installer.override_path(root, "worker.service", {})
            self.assertGreater(path.name, "zzzzzzzzzzzzzz.conf")
            installer.write_new(path, "new")
            with self.assertRaises(FileExistsError):
                installer.write_new(path, "replacement")
            self.assertEqual(path.read_text(), "new")
            self.assertEqual((folder / "zzzzzzzzzzzzzz.conf").read_text(), "old")

    def test_backup_is_consistent_and_private(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); db = root / "queue.db"
            with sqlite3.connect(db) as c:
                c.execute("CREATE TABLE sample (n INTEGER)")
                c.execute("INSERT INTO sample VALUES (42)")
            installer.backup(db, root)
            dest = next((root / ".local/state/hybrid-worker/control-v6/backups").glob("*.db"))
            self.assertEqual(dest.stat().st_mode & 0o077, 0)
            with sqlite3.connect(dest) as c:
                self.assertEqual(c.execute("SELECT n FROM sample").fetchone()[0], 42)

    def test_failure_after_switch_restores_overrides_and_services(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            parent = home / ".local/share/hybrid-worker/runtime-upgrade"
            old = parent / ("a" * 40) / "orchestrator_service.py"
            dash = home / ".local/share/hybrid-worker/dashboard-ui-v5-123456789abc/dashboard_ui.py"
            def props(unit):
                script = old if unit == installer.WORKER else dash
                return dict(ActiveState="active", ExecStart=f"path=/usr/bin/python3 ; {script}")
            calls = []
            def systemctl(*args, **kwargs):
                calls.append(args)
            with patch.object(installer.os, "umask"), patch.object(installer.Path, "home", return_value=home), \
                 patch.object(installer, "private_config", return_value=dict(free_only=True,billing_disabled_confirmed=True)), \
                 patch.object(installer, "props", side_effect=props), patch.object(installer, "process_matches", side_effect=lambda p, script: script in (old, dash)), \
                 patch.object(installer, "interpreter", return_value="/usr/bin/python3"), \
                 patch.object(installer, "wait_idle"), patch.object(installer, "idle", return_value=True), \
                 patch.object(installer, "prepare", return_value=parent / ("b"*40)), \
                 patch.object(installer, "unit_directory", return_value=home / ".config/systemd/user"), \
                 patch.object(installer, "canary_override", return_value=None), \
                 patch.object(installer, "verify_override"), patch.object(installer, "backup"), \
                 patch.object(installer, "wait_healthy", side_effect=RuntimeError("test failure")), \
                 patch.object(installer, "systemctl", side_effect=systemctl):
                with self.assertRaises(RuntimeError):
                    installer.install("b"*40)
            self.assertFalse(list((home / ".config/systemd/user").rglob("*.conf")))
            self.assertIn(("stop", installer.WORKER), calls)
            self.assertIn(("start", installer.WORKER), calls)
            self.assertIn(("restart", installer.DASH), calls)
            self.assertEqual(calls.count(("stop", installer.WORKER)), 2)

    def test_interrupted_queue_does_not_count_as_idle(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "db"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE backlog(state TEXT)")
                db.execute("INSERT INTO backlog VALUES ('INTERRUPTED')")
            self.assertFalse(installer.idle(path))
