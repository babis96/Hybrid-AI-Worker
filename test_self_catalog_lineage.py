"""Local Git regressions for a separately branched, reviewed self catalog."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import self_development as worker


class CatalogCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        worker.git(self.root, "init", "-b", "runtime")
        self.first = {"id": "HW-SD-001", "objective": "fixture",
                      "file": "shared_budget.py", "test": "test_self_first.py",
                      "expected": 1, "failure": "test_first", "depends": []}
        self.second = {"id": "HW-SD-002", "objective": "fixture",
                       "file": "backlog.py", "test": "test_self_second.py",
                       "expected": 1, "failure": "test_second", "depends": ["HW-SD-001"]}
        self.write_catalog([self.first])
        (self.root / "test_self_first.py").write_text("import unittest\n")
        self.commit("common")
        self.common = self.head()
        worker.git(self.root, "checkout", "-b", "catalog-fork")
        self.write_catalog([self.first, self.second])
        (self.root / "test_self_second.py").write_text("import unittest\n# second\n")
        self.commit("catalog append")
        self.candidate = self.head()
        worker.git(self.root, "checkout", "runtime")
        (self.root / "runtime_only.py").write_text("VALUE = 1\n")
        self.commit("runtime changes")
        self.base = self.head()

    def write_catalog(self, specs):
        (self.root / "self_development.json").write_text(json.dumps(specs))

    def commit(self, message):
        worker.git(self.root, "add", ".")
        worker.git(self.root, "commit", "-m", message)

    def head(self):
        return worker.git(self.root, "rev-parse", "HEAD").stdout.decode().strip()

    def test_separate_catalog_lineage_is_validated(self):
        self.assertEqual(worker.validate_catalog_ref(self.root, self.base, self.candidate),
                         [self.first, self.second])

    def test_non_catalog_changes_are_rejected(self):
        worker.git(self.root, "checkout", "-b", "bad-code", self.candidate)
        (self.root / "runtime_only.py").write_text("VALUE = 2\n")
        self.commit("unexpected code")
        with self.assertRaises(ValueError):
            worker.validate_catalog_ref(self.root, self.base, self.head())

    def test_existing_contract_and_spec_changes_are_rejected(self):
        worker.git(self.root, "checkout", "-b", "bad-contract", self.candidate)
        (self.root / "test_self_first.py").write_text("# changed\n")
        self.commit("changed existing test")
        with self.assertRaises(ValueError):
            worker.validate_catalog_ref(self.root, self.base, self.head())
        worker.git(self.root, "checkout", "-b", "bad-spec", self.candidate)
        self.write_catalog([dict(self.first, objective="changed"), self.second])
        self.commit("changed existing spec")
        with self.assertRaises(ValueError):
            worker.validate_catalog_ref(self.root, self.base, self.head())

    def test_runtime_contract_changes_are_rejected(self):
        (self.root / self.first["test"]).write_text("# runtime change\\n")
        self.commit("changed runtime contract")
        with self.assertRaises(ValueError):
            worker.validate_catalog_ref(self.root, self.head(), self.candidate)

    def test_malformed_catalog_and_reused_contract_are_rejected(self):
        for bad in (None, dict(self.first, id=[]), dict(self.first, file=[]),
                    dict(self.first, failure=[]), dict(self.first, depends=[[]])):
            with self.subTest(bad=bad):
                self.write_catalog([bad])
                self.commit("malformed catalog")
                with self.assertRaises(ValueError):
                    worker.catalog(self.root, self.head())
        self.write_catalog([self.first, dict(self.second, test=self.first["test"])])
        self.commit("reused contract")
        with self.assertRaises(ValueError):
            worker.catalog(self.root, self.head())

    def test_reviewed_contract_pin_is_required(self):
        content = worker.read_files(self.root, self.candidate, [self.second["test"]])[self.second["test"]]
        pin = hashlib.sha256(content).hexdigest()
        worker.verify_contracts(self.root, self.candidate, [self.second], {"HW-SD-002": pin})
        for pins in ({}, {"HW-SD-002": "0" * 64}):
            with self.assertRaises(ValueError):
                worker.verify_contracts(self.root, self.candidate, [self.second], pins)

    def test_old_local_worker_ref_is_preserved_and_rejected(self):
        worker.git(self.root, "update-ref", worker.BRANCH, self.common, "0" * 40)
        with self.assertRaises(ValueError):
            worker.ref_head(self.root, self.base)
        ref = worker.git(self.root, "rev-parse", worker.BRANCH).stdout.decode().strip()
        self.assertEqual(ref, self.common)

    def test_refresh_rejects_changes_to_previously_added_contract(self):
        with patch.object(worker, "CATALOG_REMOTE", str(self.root)), \
             patch.object(worker, "CATALOG_BRANCH", "refs/heads/catalog-fork"), \
             patch.object(worker, "_last_catalog_check", None):
            self.assertEqual(worker.sync_catalog(self.root, self.base, True), self.candidate)
            worker.git(self.root, "checkout", "catalog-fork")
            (self.root / self.second["test"]).write_text("# changed after acceptance\n")
            self.commit("change previously added contract")
            worker.git(self.root, "checkout", "runtime")
            worker._last_catalog_check = None
            self.assertEqual(worker.sync_catalog(self.root, self.base, True), self.candidate)

    def test_first_local_refresh_then_rewind_is_rejected(self):
        with patch.object(worker, "CATALOG_REMOTE", str(self.root)), \
             patch.object(worker, "CATALOG_BRANCH", "refs/heads/catalog-fork"), \
             patch.object(worker, "_last_catalog_check", None):
            self.assertEqual(worker.sync_catalog(self.root, self.base, True), self.candidate)
            worker.git(self.root, "checkout", "catalog-fork")
            worker.git(self.root, "reset", "--hard", self.common)
            worker.git(self.root, "checkout", "runtime")
            worker._last_catalog_check = None
            self.assertEqual(worker.sync_catalog(self.root, self.base, True), self.candidate)
            ref = worker.git(self.root, "rev-parse", worker.CATALOG_REF).stdout.decode().strip()
            self.assertEqual(ref, self.candidate)


if __name__ == "__main__":
    unittest.main()
