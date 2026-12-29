"""Bounded, diverse routing for verified free-model dispatches."""
import hashlib
from collections import Counter

MAX_DISPATCHES = 8
MAX_PER_PROVIDER = 3
MAX_CANDIDATES = MAX_DISPATCHES


class DispatchBudget:
    """One task's attempts, shared across candidate rounds."""
    def __init__(self):
        self.models = set()
        self.providers = Counter()
        self.pending = None

    @property
    def count(self):
        return len(self.models)

    def allows(self, model):
        key = (model["provider"], model["model"])
        return (self.count < MAX_DISPATCHES and key not in self.models
                and self.providers[key[0]] < MAX_PER_PROVIDER)

    def record(self, model):
        if not self.allows(model):
            raise ValueError("dispatch budget exhausted")
        key = (model["provider"], model["model"])
        self.models.add(key)
        self.providers[key[0]] += 1

    def defer_outcome(self, model):
        key = (model["provider"], model["model"])
        if self.pending is not None or key not in self.models:
            raise ValueError("invalid pending outcome")
        self.pending = key

    def finish_outcome(self):
        if self.pending is None:
            raise ValueError("no pending outcome")
        key, self.pending = self.pending, None
        return key


def ordered_models(models, scores, identity, attempt, budget):
    """Prefer untried providers, then health and a deterministic tie break."""
    def rank(m):
        ok, failed = scores.get((m["provider"], m["model"]), (0, 0))
        tie = hashlib.sha256((identity + "::" + str(attempt) + "::" +
                              m["provider"] + "::" + m["model"]).encode()).digest()
        return (failed / (ok + failed + 2), tie)

    groups = {}
    for model in sorted((m for m in models if budget.allows(m)), key=rank):
        groups.setdefault(model["provider"], []).append(model)
    rounds = []
    for provider, choices in groups.items():
        # A higher-ranked model may be blocked by its quota or cooldown.
        # Keep later choices available until a dispatch is actually reserved.
        for index, model in enumerate(choices):
            rounds.append((budget.providers[provider] + index, rank(model), model))
    return [model for _, _, model in sorted(rounds, key=lambda row: row[:2])]


def retryable_candidate(evidence, expected):
    """Only retry after a complete, ordinary contract failure."""
    import re
    return (isinstance(evidence, dict) and evidence.get("status") == "FAIL"
            and type(evidence.get("exit_code")) is int and evidence["exit_code"] == 1
            and type(evidence.get("executed")) is int and evidence["executed"] == expected
            and evidence.get("evidence_trust") == "process-reported"
            and isinstance(evidence.get("output_sha256"), str)
            and re.fullmatch(r"[a-f0-9]{64}", evidence["output_sha256"]) is not None
            and isinstance(evidence.get("failed_tests"), list) and bool(evidence["failed_tests"])
            and evidence.get("error_tests") == [])

def receipt_summary(evidence):
    """Keep only public-safe evidence fields; omit test output and source."""
    if not isinstance(evidence, dict):
        return {}
    result = {}
    if evidence.get("status") in ("PASS", "FAIL"):
        result["status"] = evidence["status"]
    for field in ("executed", "exit_code"):
        if type(evidence.get(field)) is int:
            result[field] = evidence[field]
    digest = evidence.get("output_sha256")
    import re
    if isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest):
        result["output_sha256"] = digest
    if evidence.get("evidence_trust") == "process-reported":
        result["evidence_trust"] = "process-reported"
    return result
