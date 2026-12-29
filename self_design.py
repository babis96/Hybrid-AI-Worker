"""Bind reviewed design tasks to existing executable self-development contracts.

This module never creates catalog entries, runs code or grants approval.
The existing catalog, queue, verifier and promotion path remain authoritative.
"""
import hashlib
import json
from pathlib import Path


def spec_digest(spec):
    raw = json.dumps(spec, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def select_bound_specs(specs, design, bindings):
    """Return only exact reviewed catalog bindings, in catalog order.

    Bindings for future catalog entries may exist. Unbound entries are never
    admitted in design-bound mode. A changed bound entry stops admission.
    """
    if not isinstance(specs, list) or not isinstance(design, dict) or not isinstance(bindings, dict):
        raise ValueError("design binding shape")
    tasks = design.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("design tasks")
    by_id = {}
    for task in tasks:
        if not isinstance(task, dict) or not isinstance(task.get("id"), str) or task["id"] in by_id:
            raise ValueError("design identity")
        by_id[task["id"]] = task
    seen = set()
    selected = []
    selected_ids = set()
    for spec in specs:
        if not isinstance(spec, dict) or not isinstance(spec.get("id"), str) or spec["id"] in seen:
            raise ValueError("catalog identity")
        sid = spec["id"]
        seen.add(sid)
        if sid not in bindings:
            continue
        binding = bindings[sid]
        if not isinstance(binding, dict) or set(binding) != {"design_id", "spec_sha256"}:
            raise ValueError("binding shape")
        tid = binding["design_id"]
        if not isinstance(tid, str) or tid not in by_id or by_id[tid].get("status") != "DESIGN_APPROVED":
            raise ValueError("design not reviewed")
        if binding["spec_sha256"] != spec_digest(spec):
            raise ValueError("catalog binding changed")
        deps = spec.get("depends")
        if not isinstance(deps, list) or any(not isinstance(d, str) or d not in selected_ids for d in deps):
            raise ValueError("bound dependency missing")
        selected.append(spec)
        selected_ids.add(sid)
    return selected


def bound_specs(specs, config):
    """Apply the optional design gate using files from the pinned runtime."""
    if config.get("self_design_enabled", True) is not True:
        return specs
    root = Path(__file__).resolve().parent
    design = json.loads((root / "HW_DESIGN_BACKLOG.json").read_text(encoding="utf-8"))
    bindings = json.loads((root / "self_design_bindings.json").read_text(encoding="utf-8"))
    return select_bound_specs(specs, design, bindings)
