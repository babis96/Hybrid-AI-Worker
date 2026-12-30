import hashlib
import unittest

from task_policy import plan


class TaskShapeContract(unittest.TestCase):
    def fixture(self):
        task = {"task_id": "HW-1", "nonce": "n1", "revision": 1,
                "objective": "Change a value", "files": ["example.py"], "suite": "unit"}
        inventory = {"example.py": b"VALUE = 1\n"}
        policy = {"files": {"example.py"}, "suites": {"unit"}}
        return task, inventory, policy

    def test_non_mapping_task_rejected(self):
        task, inventory, policy = self.fixture()
        for bad in (None, 42, False, "", [], list(task), set(task)):
            try:
                plan(bad, inventory, policy)
            except ValueError:
                continue
            except Exception as exc:
                self.fail("unexpected exception " + type(exc).__name__)
            self.fail("accepted non-dict task")

    def test_valid_task_preserved(self):
        task, inventory, policy = self.fixture()
        result = plan(task, inventory, policy)
        self.assertEqual(result["task"], task)
        self.assertEqual(result["sources"]["example.py"], hashlib.sha256(inventory["example.py"]).hexdigest())

    def test_incomplete_mapping_rejected(self):
        task, inventory, policy = self.fixture()
        del task["nonce"]
        with self.assertRaises(ValueError):
            plan(task, inventory, policy)
