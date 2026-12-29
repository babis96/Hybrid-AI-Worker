#!/usr/bin/env python3
"""Read-only, redacted diagnostic for the installed Hybrid Worker."""
import json
import re
import shutil
import sqlite3
import subprocess
from pathlib import Path


def run(args, timeout=15):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None


def main():
    config = Path.home() / ".config/hybrid-worker"
    out = {"service": {}, "configuration": {}, "tasks": [], "sandbox": "unknown"}
    p = run(["systemctl", "--user", "show", "hybrid-worker.service",
             "--property=ActiveState,SubState,MainPID,ExecStart,DropInPaths"])
    unit_command = ""
    if p and p.returncode == 0:
        props = dict(line.split("=", 1) for line in p.stdout.splitlines() if "=" in line)
        out["service"] = {k: props[k] for k in ("ActiveState", "SubState", "MainPID") if k in props}
        unit_command = props.get("ExecStart", "")
        out["service"]["has_dropin"] = bool(props.get("DropInPaths"))
    try:
        cfg = json.loads((config / "service-config.json").read_text())
        out["configuration"] = {k: cfg.get(k) is True for k in
                                ("free_only", "billing_disabled_confirmed", "self_development_enabled",
                                 "self_catalog_remote_enabled", "self_log_enabled")}
        base = cfg.get("self_development_base", "")
        out["configuration"]["pinned_build"] = base if re.fullmatch(r"[a-f0-9]{40}", str(base)) else "missing"
        root = cfg.get("self_development_root")
        if root:
            expected = Path(root).resolve() / "orchestrator_service.py"
            out["service"]["unit_points_to_pinned_worker"] = str(expected) in unit_command
            pid = out["service"].get("MainPID", "")
            if pid.isdigit() and int(pid) > 0:
                try:
                    proc = Path("/proc") / pid
                    argv = (proc / "cmdline").read_bytes().split(b"\0")
                    cwd = (proc / "cwd").resolve(strict=True)
                    args = [v.decode("utf-8", "replace") for v in argv if v]
                    out["service"]["process_uses_pinned_worker"] = any(
                        (Path(a) if Path(a).is_absolute() else cwd / a).resolve() == expected
                        for a in args if a.endswith("orchestrator_service.py"))
                    out["service"]["working_directory_matches"] = cwd == expected.parent
                except OSError:
                    out["service"]["process_identity_unavailable"] = True
            p = run(["git", "-C", root, "rev-parse", "--verify", "refs/heads/implementation/hw-self-development"])
            head = p.stdout.strip() if p and p.returncode == 0 else ""
            out["local_feature_commit"] = head if re.fullmatch(r"[a-f0-9]{40}", head) else "not_created"
    except (OSError, ValueError, TypeError):
        out["configuration_error"] = True
    try:
        db = sqlite3.connect((config / "service-backlog.db").resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            out["queue_tables"] = {name: bool(db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())
                for name in ("backlog", "self_backoff")}
            for task_id, state, raw in db.execute(
                    "SELECT id,state,result FROM backlog WHERE id LIKE 'HW-SD-%' ORDER BY id LIMIT 100"):
                if not re.fullmatch(r"HW-SD-[0-9]{3,6}", task_id):
                    continue
                entry = {"id": task_id, "state": state}
                if raw:
                    result = json.loads(raw)
                    for stage in ("baseline", "candidate"):
                        evidence = result.get(stage, {})
                        if isinstance(evidence, dict) and evidence:
                            entry[stage] = {k: evidence.get(k) for k in ("status", "executed", "exit_code")}
                    commit = result.get("commit", "")
                    if re.fullmatch(r"[a-f0-9]{40}", str(commit)):
                        entry["commit"] = commit
                    reason = result.get("reason", "")
                    if re.fullmatch(r"[A-Za-z_ ]{1,80}", str(reason)):
                        entry["reason"] = reason
                out["tasks"].append(entry)
            try:
                out["backoff"] = [{"id": i, "attempts": n, "reason": r}
                                  for i, n, r in db.execute("SELECT id,attempts,reason FROM self_backoff ORDER BY id")
                                  if re.fullmatch(r"HW-SD-[0-9]{3,6}", i) and r in ("capacity", "provider")]
            except sqlite3.OperationalError:
                pass
        finally:
            db.close()
    except (OSError, ValueError, sqlite3.Error):
        out["queue_readable"] = False
    if shutil.which("bwrap"):
        p = run(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
                 "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
                 "--ro-bind-try", "/lib64", "/lib64", "--dev", "/dev", "--proc", "/proc", "/usr/bin/true"])
        out["sandbox"] = "PASS" if p and p.returncode == 0 else "FAIL"
        if p and "Operation not permitted" in p.stderr:
            out["sandbox_reason"] = "namespace_permission"
    else:
        out["sandbox"] = "bwrap_missing"
    p = run(["journalctl", "--user", "-u", "hybrid-worker.service", "--since", "30 minutes ago",
             "--no-pager", "-o", "cat", "-n", "200"])
    if p:
        out["recent_worker_errors"] = re.findall(r"Self-development paused: ([A-Za-z_]+)", p.stdout)[-8:]
        out["recent_exception_types"] = re.findall(
            r"^([A-Za-z_][A-Za-z_0-9]*(?:Error|Exception)):", p.stdout, re.M)[-8:]
        out["catalog_refresh_unavailable"] = "Self-development catalog refresh unavailable" in p.stdout
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
