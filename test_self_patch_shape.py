import hashlib
import unittest
from task_policy import validate_patch


class PatchShapeTests(unittest.TestCase):
    def setUp(self):
        self.inventory = {"a.py": b"VALUE = 1\n"}
        self.sha = hashlib.sha256(self.inventory["a.py"]).hexdigest()
        self.plan = {"sources": {"a.py": self.sha}}
        self.op = {"path": "a.py", "before_sha256": self.sha, "replacement": "VALUE = 2\n"}

    def test_invalid_operation_rejected(self):
        for op in (None, [], "bad", dict(self.op, path=[])):
            try:
                validate_patch(self.plan, [op], self.inventory)
            except ValueError:
                continue
            except (TypeError, KeyError) as exc:
                self.fail("malformed operations must raise ValueError, got " + type(exc).__name__)
            self.fail("malformed operation accepted")

    def test_valid_operation(self):
        self.assertEqual(validate_patch(self.plan, [self.op], self.inventory), {"a.py": b"VALUE = 2\n"})

    def test_stale_operation(self):
        with self.assertRaises(ValueError):
            validate_patch(self.plan, [dict(self.op, before_sha256="wrong")], self.inventory)
