"""Read-only queue explanations and the shared retry eligibility check."""
import json


def retry_state(task_id, status, payload, receipt, retries):
    """Describe checks still needed before an operator can request a retry."""
    if status != "FAIL" or not isinstance(payload, dict) or payload.get("self_task") != task_id:
        return "unavailable"
    if type(retries) is not int or retries < 0:
        return "reconcile"
    try:
        result = json.loads(receipt) if isinstance(receipt, (str, bytes)) else receipt
    except (ValueError, TypeError):
        return "reconcile"
    if not isinstance(result, dict) or result.get("status") != "FAIL" or result.get("commit"):
        return "reconcile"
    if retries >= 3:
        return "exhausted"
    # The live Git ref must still be checked inside the control operation.
    return "check_ref"


def annotate_queue(state, fixed):
    """Explain known admission blockers without claiming work or contacting providers."""
    tasks = state["tasks"]
    states = {task["id"]: task["state"] for task in tasks}
    disabled = {tuple(pair) for pair in state.get("disabled_models", [])}
    providers = set(state.get("disabled_providers", []))
    summary = dict(pending=0, unblocked=0, blocked=0, running=0, failed=0,
                   interrupted=0, reconcile=0, retry_check=0)
    for task in tasks:
        task.pop("block_reason", None)
        status = task["state"]
        if status == "RUNNING":
            summary["running"] += 1
        elif status == "INTERRUPTED":
            summary["interrupted"] += 1
            summary["reconcile"] += 1
        elif status == "FAIL":
            summary["failed"] += 1
            if task.get("retry_state") == "reconcile":
                summary["reconcile"] += 1
            elif task.get("retry_state") == "check_ref":
                summary["retry_check"] += 1
        elif status == "PENDING":
            summary["pending"] += 1
            deps = task.get("dependencies", [])
            if state.get("dispatch_paused"):
                reason = "dispatch_paused"
            elif task.get("self_task") and state.get("self_paused"):
                reason = "self_paused"
            elif (not task.get("self_task") and task.get("lane") == "free-api"
                  and (fixed[0] in providers or tuple(fixed) in disabled)):
                reason = "model_disabled"
            elif any(dep not in states for dep in deps):
                reason = "dependency_missing"
            elif any(states[dep] in ("FAIL", "CANCELLED", "INTERRUPTED") for dep in deps):
                reason = "dependency_failed"
            elif any(states[dep] != "PASS" for dep in deps):
                reason = "dependency_waiting"
            else:
                reason = None
            if reason:
                task["block_reason"] = reason
                summary["blocked"] += 1
            else:
                summary["unblocked"] += 1
    state["insights"] = summary
    return state
