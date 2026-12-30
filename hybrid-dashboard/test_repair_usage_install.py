"""Offline regression tests for systemd drop-in selection."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import repair_usage_install as repair


class RepairTests(unittest.TestCase):
    def test_existing_provider_override_wins_over_v2_but_not_v3(self):
        old = "zzzzzzzzz-hybrid-provider-isolation.conf"
        failed = "zzzzzzzz-hybrid-usage-v2.conf"
        new = repair.override_name([old, failed])
        self.assertGreater(old, failed)
        self.assertGreater(new, old)
        self.assertEqual(repair.override_name([old, new]), new)

    def test_even_later_local_override_is_preserved(self):
        old = "zzzzzzzzzzzz-custom.conf"
        new = repair.override_name([old])
        self.assertGreater(new, old)
        self.assertEqual(repair.override_name([old, new]), new)
        with self.assertRaises(ValueError):
            repair.override_name(["z" * 250 + ".conf"])

    def test_manager_paths_and_loaded_dropins(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".config/systemd/user"
            def ctl(*args, **kwargs):
                self.assertEqual(args, ("show", "--property=UnitPath", "--value"))
                return f"/usr/lib/systemd/user {config}"
            def props(unit):
                return {"DropInPaths": str(config / (unit + ".d") / "zzzzzzzzz-provider.conf")}
            with patch.object(repair, "systemctl", side_effect=ctl), patch.object(repair, "properties", side_effect=props):
                self.assertEqual(repair.unit_dir(home), config)
                self.assertGreater(repair.OVERRIDE, "zzzzzzzzz-provider.conf")

    def test_effective_command_and_loaded_path_both_required(self):
        path = Path("/home/example/.config/systemd/user/a.service.d/new.conf")
        script = Path("/home/example/worker.py")
        props = {"DropInPaths": str(path), "ExecStart": f"/usr/bin/python3 {script}"}
        with patch.object(repair, "properties", return_value=props):
            repair.verify_override("a.service", path, script)
        for key in ("DropInPaths", "ExecStart"):
            with patch.object(repair, "properties", return_value=dict(props, **{key: ""})):
                with self.assertRaises(ValueError):
                    repair.verify_override("a.service", path, script)

    def test_no_manager_user_path_is_rejected(self):
        with patch.object(repair, "systemctl", return_value="/usr/lib/systemd/user"):
            with self.assertRaises(ValueError):
                repair.unit_dir(Path("/home/example"))


if __name__ == "__main__":
    unittest.main()
