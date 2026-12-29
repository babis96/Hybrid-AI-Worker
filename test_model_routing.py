"""Offline contracts for bounded model routing."""
import unittest

from model_routing import (DispatchBudget, MAX_DISPATCHES, MAX_PER_PROVIDER,
                           ordered_models, receipt_summary, retryable_candidate)


def model(provider, name):
    return {"provider": provider, "model": name}


class RoutingTests(unittest.TestCase):
    def test_rounds_prefer_distinct_providers(self):
        models = [model("a", "1"), model("a", "2"), model("b", "1"), model("c", "1")]
        budget = DispatchBudget()
        order = ordered_models(models, {}, "task", 0, budget)
        self.assertEqual(len({m["provider"] for m in order[:3]}), 3)
        self.assertEqual(order, ordered_models(models, {}, "task", 0, budget))
        budget.record(next(m for m in models if m["provider"] == "a"))
        order = ordered_models(models, {}, "task", 0, budget)
        self.assertNotEqual(order[0]["provider"], "a")
        self.assertNotIn(("a", next(iter(budget.models))[1]),
                         [(m["provider"], m["model"]) for m in order])

    def test_caps_and_no_repeated_model(self):
        budget = DispatchBudget()
        for i in range(MAX_PER_PROVIDER):
            budget.record(model("a", str(i)))
        self.assertFalse(budget.allows(model("a", "other")))
        with self.assertRaises(ValueError):
            budget.record(model("a", "0"))
        for i in range(MAX_DISPATCHES - MAX_PER_PROVIDER):
            budget.record(model("p" + str(i), "m"))
        self.assertFalse(budget.allows(model("new", "m")))
        with self.assertRaises(ValueError):
            budget.record(model("new", "m"))

    def test_health_changes_selection_order(self):
        models = [model("a", "bad"), model("b", "good")]
        scores = {("a", "bad"): (0, 5), ("b", "good"): (5, 0)}
        self.assertEqual(ordered_models(models, scores, "task", 0, DispatchBudget())[0], models[1])

    def test_lower_ranked_models_remain_available_after_a_skip(self):
        models = [model("a", str(i)) for i in range(5)]
        order = ordered_models(models, {}, "task", 0, DispatchBudget())
        self.assertEqual(len(order), 5)

    def test_retry_requires_complete_failure_evidence(self):
        good = {"status": "FAIL", "exit_code": 1, "executed": 3,
                "failed_tests": ["test_x"], "error_tests": [],
                "evidence_trust": "process-reported", "output_sha256": "a" * 64}
        self.assertTrue(retryable_candidate(good, 3))
        for change in ({"executed": 0}, {"exit_code": 2}, {"status": "PASS"},
                       {"error_tests": ["error"]}, {"failed_tests": []},
                       {"output_sha256": "bad"}, {"evidence_trust": "unknown"}):
            self.assertFalse(retryable_candidate(dict(good, **change), 3))
        self.assertNotIn("failed_tests", receipt_summary(good))


if __name__ == "__main__":
    unittest.main()
