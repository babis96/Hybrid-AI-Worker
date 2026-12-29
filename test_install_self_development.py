import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import install_self_development as install

SHA = "a" * 40


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.config = self.home / ".config/hybrid-worker"
        self.config.mkdir(parents=True, mode=0o700)
        self.cfg = self.config / "service-config.json"
        self.original = '{"free_only":true,"billing_disabled_confirmed":true}'
        self.cfg.write_text(self.original)
        (self.config / "gemini.key").write_text("fixture")
        for f in self.config.iterdir():
            f.chmod(0o600)
        (self.home / ".local/share/hybrid-worker/self-development" / SHA).mkdir(parents=True)
        self.override = self.home / ".config/systemd/user/hybrid-worker.service.d/90-self-development.conf"
        self.running = {"LoadState": "loaded", "ActiveState": "active", "MainPID": "123",
                        "ExecStart": "{ path=/usr/bin/python3 ; argv[]=/usr/bin/python3 /tmp/orchestrator_service.py ; }"}
        self.calls = []
        self.fail_restart = False

    def command(self, args, **kwargs):
        self.calls.append(args)
        if args[:2] == ["git", "rev-parse"]:
            return SHA + "\n"
        if args[:2] == ["git", "status"]:
            return ""
        if self.fail_restart and args == ["systemctl", "--user", "restart", install.UNIT]:
            self.fail_restart = False
            raise RuntimeError("fixture restart failed")
        return ""

    def run_install(self):
        with patch.object(install.Path, "home", return_value=self.home), \
             patch.object(install, "command", side_effect=self.command), \
             patch.object(install, "properties", return_value=self.running), \
             patch.object(install.time, "sleep"):
            install.main(SHA)

    def test_installs_without_exposing_credentials(self):
        self.run_install()
        cfg = json.loads(self.cfg.read_text())
        self.assertTrue(cfg["self_development_enabled"])
        self.assertEqual(cfg["self_development_base"], SHA)
        self.assertTrue(self.override.exists())
        self.assertEqual(len(list(self.config.glob("service-config.before-self-*.json"))), 1)
        self.assertNotIn("fixture", self.override.read_text())

    def test_failed_restart_restores_configuration(self):
        self.fail_restart = True
        with self.assertRaises(RuntimeError):
            self.run_install()
        self.assertEqual(self.cfg.read_text(), self.original)
        self.assertFalse(self.override.exists())
        self.assertEqual(sum(c == ["systemctl", "--user", "restart", install.UNIT] for c in self.calls), 2)

    def test_unconfirmed_free_configuration_stops(self):
        self.cfg.write_text('{"free_only":true,"billing_disabled_confirmed":false}')
        with self.assertRaises(ValueError):
            self.run_install()
        self.assertFalse(self.override.exists())
        self.assertFalse(self.calls)


if __name__ == "__main__":
    unittest.main()
