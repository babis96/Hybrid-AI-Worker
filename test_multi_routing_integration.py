"""Offline integration of provider diversity and shared-account reservations."""
import concurrent.futures
import json
import multiprocessing
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import multi_models as mm
from model_routing import DispatchBudget, MAX_DISPATCHES


def model(provider, name=None, group=None, limit=20):
    now = int(time.time())
    return dict(provider=provider, model=name or ("gemini-test" if provider == "gemini" else "vendor/model:free" if provider == "kilo" else "test"),
                group=group or provider + "-account", mode=mm.MODES[provider],
                verified_at=now - 1, expires_at=now + 3600, enabled=True,
                zero_cost_confirmed=True, units_per_call=1, max_input_bytes=65536,
                max_output_tokens=100, limits=dict(requests_minute=limit, requests_day=limit,
                    tokens_minute=250000, tokens_day=5000000, units_day=limit))


def reserve_alias(args):
    path, provider, identity = args
    entry = model(provider, group="shared", limit=3)
    return mm.Budget(Path(path)).reserve(entry, identity, 100)


class MultiRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cfg = dict(free_only=True, billing_disabled_confirmed=True)
        self.payload = json.dumps({"files": [{"path": "a.py", "before_sha256": "a" * 64,
                                               "source": "VALUE = 0"}]})
        self.patch = json.dumps([dict(path="a.py", before_sha256="a" * 64, replacement="VALUE = 1")])

    def test_all_providers_can_be_tried_with_atomic_reservations(self):
        providers = sorted(mm.PROVIDERS)
        models = [model(p) for p in providers]
        calls = []
        def invoke(m, *_):
            calls.append(m["provider"])
            return self.patch if len(calls) == len(providers) else "invalid"
        with patch.object(mm, "load", return_value=models), patch.object(mm, "private_read", return_value="fixture"), \
             patch.object(mm, "invoke", side_effect=invoke):
            self.assertEqual(mm.generate(self.root, self.cfg, "task", self.payload), self.patch)
        self.assertEqual(len(calls), MAX_DISPATCHES)
        self.assertEqual(set(calls), set(providers))
        with closing(sqlite3.connect(self.root / "ledger.db")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], len(providers))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ai22").fetchone()[0], len(providers))

    def test_multiple_free_models_of_one_provider_can_be_used(self):
        models = [model("gemini", "gemini-" + str(i)) for i in range(3)]
        calls = []
        def invoke(m, *_):
            calls.append(m["model"])
            return self.patch if len(calls) == 3 else "invalid"
        with patch.object(mm, "load", return_value=models), patch.object(mm, "private_read", return_value="fixture"), \
             patch.object(mm, "invoke", side_effect=invoke):
            self.assertEqual(mm.generate(self.root, self.cfg, "task", self.payload), self.patch)
        self.assertEqual(len(set(calls)), 3)

    def test_budget_is_shared_across_candidate_rounds(self):
        models = [model("gemini"), model("groq"), model("nvidia")]
        state = DispatchBudget()
        cfg = dict(self.cfg, _dispatch_budget=state)
        calls = []
        def invoke(m, *_):
            calls.append(m["provider"])
            return self.patch
        with patch.object(mm, "load", return_value=models), patch.object(mm, "private_read", return_value="fixture"), \
             patch.object(mm, "invoke", side_effect=invoke):
            for _ in range(3):
                self.assertEqual(mm.generate(self.root, cfg, "task", self.payload), self.patch)
                mm.record_candidate_outcome(self.root, state, True)
        self.assertEqual(len(set(calls)), 3)
        self.assertEqual(state.count, 3)

    def test_noop_and_unknown_patch_are_rejected(self):
        noop = json.dumps([dict(path="a.py", before_sha256="a" * 64, replacement="VALUE = 0")])
        unknown = json.dumps([dict(path="other.py", before_sha256=None, replacement="VALUE = 1")])
        self.assertFalse(mm.valid_patch(noop, self.payload))
        self.assertFalse(mm.valid_patch(unknown, self.payload))

    def test_provider_and_global_caps_apply_to_aliases(self):
        a = model("gemini", group="shared", limit=2)
        b = model("groq", group="shared", limit=2)
        self.assertEqual(len(mm.validate(dict(version=1, models=[a, b]))), 2)
        db = self.root / "quota.db"
        mm.Budget(db)
        def reserve(i):
            return mm.Budget(db).reserve(a if i % 2 else b, str(i), 100)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(reserve, range(24))), 2)
        other = model("nvidia", group="other", limit=2)
        self.assertTrue(mm.Budget(db).reserve(other, "independent", 100))

    def test_shared_alias_quota_across_processes(self):
        path = self.root / "multiprocess.db"
        mm.Budget(path)
        jobs = [(str(path), "gemini" if i % 2 else "groq", str(i)) for i in range(20)]
        with multiprocessing.get_context("spawn").Pool(4) as pool:
            self.assertEqual(sum(pool.map(reserve_alias, jobs)), 3)

    def test_conflicting_group_limits_and_provider_mappings_rejected(self):
        a = model("gemini", group="shared")
        b = model("groq", group="shared", limit=3)
        with self.assertRaises(ValueError):
            mm.validate(dict(version=1, models=[a, b]))
        with self.assertRaises(ValueError):
            mm.validate(dict(version=1, models=[a, dict(a, model="gemini-other", group="other")]))


if __name__ == "__main__":
    unittest.main()
