import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).parent / "hybrid-dashboard/control-v6/control_view.py"
spec = importlib.util.spec_from_file_location("control_view_test", path)
view = importlib.util.module_from_spec(spec)
spec.loader.exec_module(view)


class LocalViewTests(unittest.TestCase):
    def test_recovery_is_visible_and_retry_is_not_offered(self):
        state = dict(dispatch_paused=False, self_paused=False, self_enabled=True,
                     maximum=1, self_limit=0, revision=0, disabled_models=[],
                     disabled_providers=[], models=[], catalog={}, catalog_available=True,
                     requests={}, audit=[], insights={"blocked": 1, "reconcile": 1, "retry_check": 0},
                     tasks=[dict(id="A", state="FAIL", self_task=True, retries=0, lane="free-api",
                                 dependencies=[], recovery_required=True, retry_state="reconcile")])
        html = view.render(state, "token")
        self.assertIn("Σημεία προσοχής", html)
        self.assertIn('href="#task-A"', html)
        self.assertNotIn('data-action="task.retry"', html)
        state["tasks"][0].update(recovery_required=False, retry_state="check_ref")
        self.assertIn('data-action="task.retry"', view.render(state, "token"))


if __name__ == "__main__":
    unittest.main()
