"""Synthetic tests for design-bound self-development admission."""
import copy
import unittest

from self_design import select_bound_specs, spec_digest


class DesignBindingTests(unittest.TestCase):
    def setUp(self):
        self.specs = [
            {"id": "HW-SD-001", "file": "a.py", "test": "test_self_a.py", "depends": []},
            {"id": "HW-SD-002", "file": "b.py", "test": "test_self_b.py", "depends": ["HW-SD-001"]},
        ]
        self.design = {"tasks": [{"id": "HW-TB-001", "status": "DESIGN_APPROVED"},
                                 {"id": "HW-TB-002", "status": "DESIGN_APPROVED"}]}
        self.bindings = {
            s["id"]: {"design_id": "HW-TB-00" + str(i + 1), "spec_sha256": spec_digest(s)}
            for i, s in enumerate(self.specs)
        }

    def test_selects_only_reviewed_catalog_entries(self):
        self.assertEqual(select_bound_specs(self.specs, self.design, self.bindings), self.specs)
        self.assertEqual(select_bound_specs(self.specs[:1], self.design, self.bindings), self.specs[:1])
        self.assertEqual(select_bound_specs(self.specs, self.design, {}), [])

    def test_changed_objective_or_scope_rejected(self):
        for key in ("objective", "file", "test", "depends"):
            specs = copy.deepcopy(self.specs)
            specs[0][key] = "changed"
            with self.subTest(key=key), self.assertRaises(ValueError):
                select_bound_specs(specs, self.design, self.bindings)

    def test_missing_dependency_rejected(self):
        del self.bindings["HW-SD-001"]
        with self.assertRaises(ValueError):
            select_bound_specs(self.specs, self.design, self.bindings)

    def test_unreviewed_or_duplicate_design_rejected(self):
        self.design["tasks"][0]["status"] = "PLANNED"
        with self.assertRaises(ValueError):
            select_bound_specs(self.specs, self.design, self.bindings)
        self.design["tasks"].append(dict(self.design["tasks"][0]))
        with self.assertRaises(ValueError):
            select_bound_specs(self.specs, self.design, self.bindings)

    def test_duplicate_catalog_and_bad_binding_rejected(self):
        with self.assertRaises(ValueError):
            select_bound_specs(self.specs + self.specs[:1], self.design, self.bindings)
        self.bindings["HW-SD-001"]["extra"] = True
        with self.assertRaises(ValueError):
            select_bound_specs(self.specs, self.design, self.bindings)


if __name__ == "__main__":
    unittest.main()
