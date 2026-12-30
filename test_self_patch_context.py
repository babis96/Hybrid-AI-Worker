import hashlib
import unittest

from task_policy import validate_patch


class PatchContextContract(unittest.TestCase):
    def fixture(self):
        raw = b"VALUE = 1\n"
        digest = hashlib.sha256(raw).hexdigest()
        plan = {"sources": {"example.py": digest}}
        inventory = {"example.py": raw}
        patch = [{"path": "example.py", "before_sha256": digest, "replacement": "VALUE = 2\n"}]
        return plan, patch, inventory

    def test_invalid_plan_or_inventory_rejected(self):
        plan, patch, inventory = self.fixture()
        cases = ((None, inventory), ({}, inventory), ({"sources": None}, inventory),
                 ({"sources": []}, inventory), (plan, None), (plan, []))
        for bad_plan, bad_inventory in cases:
            try:
                validate_patch(bad_plan, patch, bad_inventory)
            except ValueError:
                continue
            except Exception as exc:
                self.fail("unexpected exception " + type(exc).__name__)
            self.fail("accepted invalid patch context")

    def test_valid_patch_preserved(self):
        plan, patch, inventory = self.fixture()
        self.assertEqual(validate_patch(plan, patch, inventory), {"example.py": b"VALUE = 2\n"})

    def test_stale_patch_rejected(self):
        plan, patch, inventory = self.fixture()
        patch[0]["before_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            validate_patch(plan, patch, inventory)
