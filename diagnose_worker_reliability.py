#!/usr/bin/env python3
"""Read-only, redacted worker diagnostics. No provider requests."""
from collections import Counter
import json
import subprocess
from pathlib import Path

import worker_control as control
from worker_diagnostics import self_summary


def report(path):
    state = control.snapshot(path / "service-backlog.db")
    cfg = json.loads((path / "service-config.json").read_text(encoding="utf-8"))
    try:
        catalog = control.local_catalog(cfg)
        available = True
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError):
        catalog, available = {}, False
    state.update(catalog=catalog, catalog_available=available,
                 self_enabled=cfg.get("self_development_enabled") is True)
    tasks = state["tasks"]
    return {
        "self_development": self_summary(state),
        "task_states": dict(Counter(t["state"] for t in tasks)),
        "failure_categories": dict(Counter(t.get("failure", "unknown") for t in tasks
                                           if t["state"] in ("FAIL", "INTERRUPTED"))),
        "failures": [{"id": t["id"], "state": t["state"], "category": t.get("failure", "unknown")}
                     for t in tasks if t["state"] in ("FAIL", "INTERRUPTED")],
        "provider_requests_sent": 0,
    }


if __name__ == "__main__":
    print(json.dumps(report(Path.home() / ".config/hybrid-worker"), ensure_ascii=False, indent=2))
