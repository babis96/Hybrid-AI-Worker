import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "installer", Path(__file__).with_name("install_worker_catalog_v12.py"))
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class CampaignCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.runtime = self.home / "new"
        self.units = self.home / ".config/systemd/user"
        self.parent = self.home / ".local/share/hybrid-worker/runtime-upgrade"
        self.old = self.parent / ("03e2c0055b764f2dd6cb4ba20460e91a4bf8bd25")
        self.old.mkdir(parents=True)
        self.previous = self.parent / ("a" * 40)
        (self.previous / "hybrid-dashboard").mkdir(parents=True)
        (self.runtime / "hybrid-dashboard").mkdir(parents=True)
        for name in ("control_canary.py", "meter_canary.py"):
            (self.previous / "hybrid-dashboard" / name).write_bytes(b"reviewed wrapper")
            (self.runtime / "hybrid-dashboard" / name).write_bytes(b"reviewed wrapper")
        (self.runtime / "scheduled_canaries.py").write_bytes(b"reviewed campaign")
        self.runner = self.home / ".local/share/hybrid-worker/canary-campaign-v1/runner.py"
        self.runner.parent.mkdir(parents=True)
        self.runner.write_bytes(b"reviewed campaign")

    def properties(self, args, timer="active", state="inactive", load="loaded"):
        def props(unit):
            if unit == installer.TIMER:
                return {"ActiveState": timer}
            command = " ".join(map(str, args))
            return {"LoadState": load, "ActiveState": state,
                    "ExecStart": "{ path=/usr/bin/python3 ; argv[]=" + command + " ; ignore_errors=no ; }"}
        return props

    def git(self, args, path):
        if args == ["rev-parse", "HEAD"]:
            return path.name
        if args == ["status", "--porcelain", "--untracked-files=no"]:
            return ""
        raise AssertionError(args)

    def adapt(self, args, **kwargs):
        with patch.object(installer, "props", side_effect=self.properties(args, **kwargs)), \
             patch.object(installer, "git", side_effect=self.git):
            return installer.canary_override(self.units, self.home, self.runtime, "/usr/bin/python3", "b"*40)

    def wrapper_args(self, name):
        flag = "--control-sha" if name == "control_canary.py" else "--meter-sha"
        return ["/usr/bin/python3", "-B", self.previous / "hybrid-dashboard" / name,
                "--runtime", self.old, "--runner", self.runner, flag, self.previous.name]

    def test_control_and_meter_upgrade_to_same_controlled_wrapper(self):
        for name in ("control_canary.py", "meter_canary.py"):
            with self.subTest(name=name):
                path, content, script = self.adapt(self.wrapper_args(name))
                self.assertEqual(script, self.runtime / "hybrid-dashboard/control_canary.py")
                self.assertIn("--control-sha " + "b"*40, content)
                self.assertIn("--runner " + str(self.runner), content)
                self.assertTrue(str(path).endswith(".conf"))
                self.assertNotIn("--meter-sha", content)

    def test_legacy_direct_runner_is_wrapped_and_metered(self):
        _, content, _ = self.adapt(["/usr/bin/python3", "-B", self.runner, "--tick", "--runtime", self.old])
        self.assertIn("control_canary.py", content)

    def test_unknown_active_command_refused(self):
        with self.assertRaisesRegex(ValueError, "Unrecognized active") as caught:
            self.adapt(["/usr/bin/python3", "-B", "/tmp/unreviewed.py", "secret-value"])
        self.assertIn('"wrapper": "other"', str(caught.exception))
        self.assertNotIn("secret-value", str(caught.exception))
        self.assertNotIn("/tmp/", str(caught.exception))

    def test_unknown_inactive_command_left_alone(self):
        self.assertIsNone(self.adapt(["/usr/bin/python3", "-B", "/tmp/unreviewed.py"], timer="inactive"))

    def test_modified_wrapper_refused(self):
        (self.previous / "hybrid-dashboard/control_canary.py").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "Unrecognized active"):
            self.adapt(self.wrapper_args("control_canary.py"))

    def test_modified_runner_refused(self):
        self.runner.write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "runner differs"):
            self.adapt(self.wrapper_args("control_canary.py"))

    def test_wrong_sha_or_arguments_refused(self):
        args = self.wrapper_args("control_canary.py")
        for change in (["--control-sha", "c"*40], ["--meter-sha", "a"*40]):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    self.adapt(args[:-2] + change)

    def test_missing_service_with_active_timer_refused(self):
        with self.assertRaisesRegex(ValueError, "no recognized service"):
            self.adapt([], load="not-found")

    def test_no_campaign_is_a_noop(self):
        self.assertIsNone(self.adapt([], timer="inactive", load="not-found"))

    def test_sandbox_preflight_requires_bwrap_and_checks_namespaces(self):
        with patch.object(installer.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "requires bwrap"):
                installer.sandbox_preflight()
        with patch.object(installer.shutil, "which", return_value="/usr/bin/bwrap"), \
             patch.object(installer, "run", side_effect=RuntimeError("denied")) as run:
            with self.assertRaisesRegex(ValueError, "Services were left unchanged"):
                installer.sandbox_preflight()
            self.assertIn("--unshare-all", run.call_args.args[0])


class PreviousRuntimeTests(unittest.TestCase):
    def exercise(self, previous, expect_preflight):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            runtime = home / ".local/share/hybrid-worker/runtime-upgrade" / previous
            worker = {"ActiveState": "active", "ExecStart": "/usr/bin/python3 -B " +
                      str(runtime / "orchestrator_service.py")}
            dash = {"ActiveState": "active", "ExecStart": "/usr/bin/python3 -B " +
                    str(runtime / "hybrid-dashboard/control-v6/dashboard_ui.py")}
            class ReachedPreflight(RuntimeError):
                pass
            with patch.object(installer.Path, "home", return_value=home), \
                 patch.object(installer.os, "umask"), \
                 patch.object(installer, "private_config", return_value={
                     "free_only": True, "billing_disabled_confirmed": True}), \
                 patch.object(installer, "props", side_effect=[worker, dash]), \
                 patch.object(installer, "process_matches", side_effect=lambda p, path: str(path) in p["ExecStart"]), \
                 patch.object(installer, "interpreter", return_value="/usr/bin/python3"), \
                 patch.object(installer, "sandbox_preflight", side_effect=ReachedPreflight):
                if expect_preflight:
                    with self.assertRaises(ReachedPreflight):
                        installer.install("a" * 40)
                else:
                    with self.assertRaisesRegex(ValueError, "Current worker or dashboard differs"):
                        installer.install("a" * 40)

    def test_v11_services_are_accepted(self):
        self.exercise("2f30e917a4f274b347036002131acf50dfbf948f", True)

    def test_v10_services_are_rejected(self):
        self.exercise("d8b3a295fc07c0f2e5ccb8f7387d5761ae4fa44f", False)


if __name__ == "__main__":
    unittest.main()
