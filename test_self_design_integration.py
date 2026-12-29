"""Exercise the existing self worker with design-bound admission offline."""
import unittest
from unittest.mock import patch

import self_development as sd
import test_self_development as fixture


class DesignWorkerIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.SelfDevelopmentTests("test_two_real_git_commits_and_tests")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.cfg = dict(self.fixture.cfg, self_design_enabled=True)

    def test_worker_promotes_only_bound_tasks(self):
        f = self.fixture
        with patch.object(sd, "eligible", return_value=["synthetic"]):
            for expected in ("HW-SD-001", "HW-SD-002"):
                sd.admit(f.queue, f.root, self.cfg)
                task, row, token = f.queue.claim_lane("free-api")
                self.assertEqual(task, expected)
                result = sd.run_task(f.root, self.cfg, task, row,
                                     f.fixture_provider, f.fixture_runner)
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["verification"]["status"], "PASS")
                self.assertTrue(f.queue.finish(task, token, result))
            sd.admit(f.queue, f.root, self.cfg)
        self.assertIsNone(f.queue.claim_lane("free-api"))
        self.assertNotEqual(sd.ref_head(f.root, f.base), f.base)
        self.assertEqual(sd.git(f.root, "rev-parse", "HEAD").stdout.decode().strip(), f.base)

    def test_unbound_task_is_rejected_before_provider(self):
        f = self.fixture
        with patch.object(sd, "eligible", return_value=["synthetic"]):
            sd.admit(f.queue, f.root, self.cfg)
        task, row, _ = f.queue.claim_lane("free-api")
        with patch("self_design.bound_specs", return_value=[]):
            with self.assertRaisesRegex(ValueError, "unbound"):
                sd.run_task(f.root, self.cfg, task, row, f.fixture_provider, f.fixture_runner)


if __name__ == "__main__":
    unittest.main()
