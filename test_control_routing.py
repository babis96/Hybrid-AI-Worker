from contextlib import nullcontext
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import generic_gemini
import multi_models as mm
from self_queue import SelfQueue
import worker_control as ctl
from test_multi_routing_integration import model


class RoutingControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Path(self.tmp.name)
        self.db = self.p / "service-backlog.db"
        SelfQueue(self.db)
        self.i = 0

    def tearDown(self):
        self.tmp.cleanup()

    def change(self, action, target=None):
        self.i += 1
        ctl.apply(self.db, dict(request_id=f"{self.i:032x}", revision=self.i-1,
                  action=action, target=target, value=None),
                  {ctl.FIXED, ("groq", "test")}, {}, 1, True)

    def test_disabled_model_never_reserves_or_invokes(self):
        self.change("model.disable", ["groq", "test"])
        models = [model("groq"), model("gemini", "gemini-test")]
        payload = json.dumps({"files":[{"path":"a.py","before_sha256":"a"*64,"source":"a"}]})
        reply = json.dumps([{"path":"a.py","before_sha256":"a"*64,"replacement":"b"}])
        with patch.object(mm, "load", return_value=models), patch.object(mm, "private_read", return_value="key"), \
             patch("unified_budget.open_budget") as budget, patch("quota_reconciliation.reconcile"), patch.object(mm, "measure", return_value=nullcontext()), \
             patch.object(mm, "invoke", return_value=reply) as invoke:
            budget.return_value.scores.return_value = {}
            budget.return_value.reserve.return_value = True
            self.assertEqual(mm.generate(self.p, {"_operator_control_path":self.db}, "T", payload), reply)
            self.assertEqual(invoke.call_count, 1)
            self.assertEqual(invoke.call_args.args[0]["provider"], "gemini")
            self.assertEqual(budget.return_value.reserve.call_count, 1)

    def test_fixed_gemini_guard_precedes_transport(self):
        self.change("model.disable", list(ctl.FIXED))
        with patch("urllib.request.build_opener") as network:
            with self.assertRaises(ctl.ModelDisabled):
                generic_gemini.generate("{}", "key", free_confirmed=True, control_db=self.db)
            network.assert_not_called()

    def test_existing_canary_honors_pause_and_model(self):
        path = Path(__file__).parent / "hybrid-dashboard/control_canary.py"
        spec = importlib.util.spec_from_file_location("control_canary_test", path)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        self.assertTrue(mod.can_dispatch(self.db, "groq", "test"))
        self.change("model.disable", ["groq", "test"])
        self.assertFalse(mod.can_dispatch(self.db, "groq", "test"))
        self.change("dispatch.pause")
        self.assertFalse(mod.can_dispatch(self.db, *ctl.FIXED))

    def test_retry_rejects_moved_development_ref(self):
        import subprocess
        import self_development as sd
        repo = self.p / "repo"; repo.mkdir()
        def git(*args):
            return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=Test",
                                   "-c", "user.email=test@localhost", "-C", str(repo), *args],
                                  check=True, capture_output=True, text=True).stdout.strip()
        git("init", "--quiet")
        (repo / "a").write_text("one")
        git("add", "a"); git("commit", "--quiet", "-m", "base")
        base = git("rev-parse", "HEAD")
        cfg = dict(self_development_enabled=True, self_development_root=str(repo), self_development_base=base)
        payload = dict(self_task="HW-SD-001", parent=base)
        self.assertFalse(ctl.retry_safe(cfg, "HW-SD-001", payload))
        git("update-ref", sd.BRANCH, base)
        self.assertTrue(ctl.retry_safe(cfg, "HW-SD-001", payload))
        (repo / "a").write_text("two")
        git("commit", "-am", "advance", "--quiet")
        git("update-ref", sd.BRANCH, git("rev-parse", "HEAD"))
        self.assertFalse(ctl.retry_safe(cfg, "HW-SD-001", payload))
