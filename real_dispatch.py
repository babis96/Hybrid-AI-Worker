"""Bounded patch attempts with feedback for the existing approved task lane."""
import hashlib
import json

from shared_budget import MAX_DAILY_CALLS
from approved_scope import authorize
from anchored_provider import propose
from pinned_inventory import inventory
from dispatcher import dispatch
from adversarial_budget import ADVERSARIAL
from acceptance_budget import CHECKS
from quality_gate import evaluate
from node_acceptance import run as acceptance

SAFE_CASES = (
    "oversized response blocks subsequent empty response", "within budget remains allowed",
    "oversized response blocked", "exact exhaustion permits empty response",
    "zero budget permits empty response", "exact exhaustion blocks positive response and subsequent empty response",
)
MAX_FEEDBACK_BYTES = 32768


def patch_digest(edits):
    # The validated edits have unique paths. Order does not change their effect.
    raw = json.dumps(sorted(edits, key=lambda e: e["path"]), sort_keys=True,
                     separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(raw).hexdigest()


def retry_feedback(history, edits, digest):
    """Keep candidate content transient and bound the prompt sent to the same provider."""
    if not history:
        return []
    last = dict(history[-1], patch_sha256=digest,
                instruction="The previous patch failed. Use the failed cases to propose a different patch.")
    encoded = json.dumps(edits, ensure_ascii=True).encode()
    if len(encoded) <= MAX_FEEDBACK_BYTES:
        last["candidate_edits"] = edits
    return [*history[:-1], last]


def failed_cases(result):
    checks = result.get("checks", {})
    found = set(result.get("failed_assertions", []) or [])
    if isinstance(checks, dict):
        for name in ("acceptance", "adversarial"):
            item = checks.get(name)
            if isinstance(item, dict):
                found.update(x for x in item.get("failed_assertions", []) or [] if isinstance(x, str))
    return [name for name in SAFE_CASES if name in found]


def execute(task, approval, root, db, provider, runner, free_confirmed=False, daily_limit=MAX_DAILY_CALLS):
    authorize(task, approval)
    inv = inventory(root, task["commit"], task["files"], approval["files"])
    if task["suite"] == "node-budget":
        def runner(staged):
            gate = evaluate(staged, lambda s: acceptance(s, CHECKS, 3),
                            lambda s: acceptance(s, ADVERSARIAL, 6))
            return dict(gate["checks"]["adversarial"], status=gate["status"], checks=gate["checks"])
    history, seen, previous, digest = [], set(), None, None
    for attempt in (1, 2):
        feedback = retry_feedback(history, previous, digest) if previous is not None else []
        edits = propose(task, approval, root, db, lambda payload: provider(payload, feedback),
                        attempt, free_confirmed, daily_limit)
        fingerprint = patch_digest(edits)
        if fingerprint in seen:
            return {"status": "FAIL", "reason": "repeated patch", "attempts": history}
        seen.add(fingerprint)
        envelope = {k: task[k] for k in ("task_id", "nonce", "revision", "suite")}
        envelope["edits"] = edits
        result = dispatch(envelope, inv, {task["suite"]: set(task["files"])}, {task["suite"]: runner})
        receipt = {"status": result["status"], "attempt": attempt,
                   "exit_code": result["result"].get("exit_code")}
        if task["suite"] == "node-budget":
            receipt["failed_cases"] = failed_cases(result["result"])
        history.append(receipt)
        if result["status"] == "PASS":
            return dict(result, edits=edits, attempts=history)
        previous, digest = edits, fingerprint
    return dict(result, edits=edits, attempts=history)
