"""Bounded, non-secret explanations for worker state and stored results."""

import json
import re
from urllib.error import URLError


REASONS = {
    "candidate tests failed": "candidate_tests",
    "WAL regression failed": "regression",
    "sandbox unavailable": "sandbox",
    "expected baseline failure not demonstrated": "baseline",
    "baseline not demonstrated": "baseline",
    "model disabled by operator": "model_disabled",
    "repeated patch": "repeated_patch",
    "already satisfied": "already_satisfied",
}
CODES = frozenset(REASONS.values()) | {
    "network", "authentication", "rate_limit", "provider", "capacity",
    "invalid_data", "runtime", "recovery_unconfirmed", "unknown",
}


def exception_code(exc):
    """Classify without retaining exception messages, URLs or credentials."""
    status = getattr(exc, "code", None)
    if type(status) is int:
        if status in (401, 403):
            return "authentication"
        if status == 429:
            return "rate_limit"
        if 400 <= status < 600:
            return "provider"
    if isinstance(exc, RuntimeError):
        match = re.fullmatch(r"gemini http error: ([45][0-9]{2})", str(exc))
        if match:
            return "authentication" if match[1] in ("401", "403") else "rate_limit" if match[1] == "429" else "provider"
    if isinstance(exc, (TimeoutError, ConnectionError, URLError)):
        return "network"
    if isinstance(exc, (ValueError, TypeError, KeyError)):
        return "invalid_data"
    return "runtime"


def result_code(raw):
    """Return a fixed category only. Older receipts may have no cause."""
    try:
        value = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except (ValueError, TypeError):
        return "unknown"
    if not isinstance(value, dict):
        return "unknown"
    reason = value.get("reason")
    if isinstance(reason, str):
        if reason in CODES:
            return reason
        if reason in REASONS:
            return REASONS[reason]
        if reason in ("TimeoutError", "ConnectionError", "URLError"):
            return "network"
        if reason in ("ValueError", "TypeError", "KeyError", "JSONDecodeError"):
            return "invalid_data"
    for field, code in (("verification", "regression"), ("candidate", "candidate_tests"),
                        ("baseline", "baseline")):
        evidence = value.get(field)
        if isinstance(evidence, dict) and evidence.get("status") == "FAIL":
            return code
    return "unknown"


def self_summary(state):
    """Describe the installed catalog and queue without admitting any work."""
    tasks = {t["id"]: t for t in state["tasks"]}
    catalog = state.get("catalog", {})
    pending = running = eligible = blocked = failed = 0
    for task in tasks.values():
        if not task.get("self_task"):
            continue
        status = task["state"]
        pending += status == "PENDING"
        running += status == "RUNNING"
        failed += status in ("FAIL", "INTERRUPTED")
    for task_id, spec in catalog.items():
        if task_id in tasks:
            continue
        deps = spec.get("depends", [])
        if all(tasks.get(dep, {}).get("state") == "PASS" for dep in deps):
            eligible += 1
        else:
            blocked += 1
    if not state.get("self_enabled"):
        status = "disabled"
    elif state.get("dispatch_paused") or state.get("self_paused"):
        status = "paused"
    elif not state.get("catalog_available"):
        status = "catalog_unavailable"
    elif any(t.get("self_task") and (t["state"] == "INTERRUPTED" or t.get("recovery_required"))
             for t in tasks.values()):
        status = "needs_recovery"
    elif running:
        status = "running"
    elif pending:
        status = "waiting"
    elif eligible:
        status = "ready"
    elif blocked:
        status = "dependencies_blocked"
    elif failed:
        status = "failed"
    else:
        status = "catalog_exhausted"
    return dict(status=status, eligible=eligible, blocked=blocked,
                pending=pending, running=running, failed=failed)
