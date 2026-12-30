import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

path = Path(__file__).parent / "hybrid-dashboard/install_worker_insights_v10.py"
spec = importlib.util.spec_from_file_location("insights_installer", path)
installer = importlib.util.module_from_spec(spec)
import sys
sys.path.insert(0, str(path.parent))
try:
    spec.loader.exec_module(installer)
finally:
    sys.path.pop(0)


class InstallerTests(unittest.TestCase):
    def test_pinned_parent_is_required(self):
        self.assertEqual(installer.installer.BASE, "7cfad0060d81282fe42abb807cb9d1fadb5112eb")
        sha = "a" * 40
        responses = [sha, "", "", "tree " + "b" * 40 + "\nparent " + "c" * 40]
        with patch.object(installer.installer, "git", side_effect=responses):
            with self.assertRaisesRegex(ValueError, "Unexpected runtime parent"):
                installer.installer.verify_runtime(Path("/tmp/example"), sha)

    def test_additional_tests_run_before_runtime_is_accepted(self):
        runtime = Path("/tmp/example")
        with patch.object(installer, "_prepare", return_value=runtime), \
             patch.object(installer.installer, "run") as run, \
             patch.object(installer.installer, "verify_runtime") as verify:
            self.assertEqual(installer.prepare(runtime.parent, "a" * 40, "python3", {}), runtime)
            self.assertIn("test_worker_insights", run.call_args.args[0])
            self.assertIn("test_install_worker_insights_v10", run.call_args.args[0])
            verify.assert_called_once_with(runtime, "a" * 40)


if __name__ == "__main__":
    unittest.main()
