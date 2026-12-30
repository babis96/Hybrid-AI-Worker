"""Offline installer tests. All systemd and network operations are mocked."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import install_dashboard_ui_v5 as installer


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.runtime = self.home / ".local/share/hybrid-worker/runtime-upgrade" / installer.RUNTIME_SHA
        self.runtime.mkdir(parents=True)
        self.target = self.home / ".local/share/hybrid-worker/dashboard-ui-v5-test"
        self.units = self.home / ".config/systemd/user"
        self.dropdir = self.units / (installer.DASH + ".d")
        self.calls = []
        self.switched = False

    def fake_systemctl(self, *args, **kwargs):
        self.calls.append(args)
        if args[:2] == ("restart", installer.DASH):
            self.switched = bool(list(self.dropdir.glob("*.conf")))
        return ""

    def fake_properties(self, unit):
        self.assertEqual(unit, installer.DASH)
        overrides = list(self.dropdir.glob("*.conf"))
        old = self.home / ".local/share/hybrid-worker/dashboard-ui-v4-8af07a463b44/dashboard_ui.py"
        spec = str(self.target / "dashboard_ui.py") if overrides else str(old)
        return {"ActiveState": "active", "MainPID": "123", "ExecStart": spec,
                "DropInPaths": " ".join(str(p) for p in overrides)}

    def fake_process(self, props, script):
        active = self.target / "dashboard_ui.py" if self.switched else self.home / ".local/share/hybrid-worker/dashboard-ui-v4-8af07a463b44/dashboard_ui.py"
        return script == active

    def exercise(self, health_error=False):
        with patch.object(installer.Path, "home", return_value=self.home), \
             patch.object(installer, "properties", side_effect=self.fake_properties), \
             patch.object(installer, "interpreter", return_value="/usr/bin/python3"), \
             patch.object(installer, "prepare", return_value=self.target), \
             patch.object(installer, "process_matches", side_effect=self.fake_process), \
             patch.object(installer, "unit_directory", return_value=self.units), \
             patch.object(installer, "systemctl", side_effect=self.fake_systemctl), \
             patch.object(installer, "health", side_effect=RuntimeError("test failure") if health_error else None):
            installer.install("a"*40)

    def test_only_dashboard_restarted(self):
        self.exercise()
        self.assertTrue(self.switched)
        self.assertEqual(len(list(self.dropdir.glob("*.conf"))), 1)
        self.assertEqual([x for x in self.calls if x[0] == "restart"], [("restart", installer.DASH)])
        self.assertFalse(any(installer.WORKER in x for x in self.calls))

    def test_failure_removes_only_new_override_and_restores_dashboard(self):
        self.dropdir.mkdir(parents=True)
        old = self.dropdir / "zzzzzzzzzzz-hybrid-dashboard-ui-v4.conf"
        old.write_text("existing")
        with self.assertRaises((ValueError, RuntimeError)):
            self.exercise(health_error=True)
        self.assertEqual(list(self.dropdir.glob("*.conf")), [old])
        self.assertEqual(old.read_text(), "existing")

    def test_health_failure_rolls_back(self):
        with self.assertRaises(RuntimeError):
            self.exercise(health_error=True)
        self.assertEqual(list(self.dropdir.glob("*.conf")), [])
        self.assertEqual([x for x in self.calls if x[0] == "restart"],
                         [("restart", installer.DASH), ("restart", installer.DASH)])

    def test_override_sorts_after_existing_names(self):
        for names in ([], ["zzzzzzzzzz-hybrid-usage-v3.conf"], ["zzzzzzzzzzzz-custom.conf"]):
            self.assertTrue(all(installer.override_name(names) > n for n in names))
        with self.assertRaises(ValueError):
            installer.override_name(["bad/name.conf"])

    def test_path_and_file_integrity(self):
        with self.assertRaises(ValueError):
            installer.safe_path("/tmp/a b")
        with self.assertRaises(ValueError):
            installer.verify_files(self.home)
        with self.assertRaises(ValueError):
            installer.install("bad-sha")

    def test_manifest_matches_packaged_assets(self):
        installer.verify_files(Path(__file__).parent)


if __name__ == "__main__":
    unittest.main()
