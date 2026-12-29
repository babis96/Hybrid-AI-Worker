#!/usr/bin/env python3
"""Install the pinned scheduled-batch runtime without changing credentials or quotas."""
import argparse
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

OLD = "cbdfadc1b0560341ecaec5c68c7432a1874decd5"
REMOTE = "https://github.com/babis96/Hybrid-AI-Worker.git"
UNIT = "hybrid-worker.service"
GIT_ENV = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_NO_REPLACE_OBJECTS": "1", "GIT_TERMINAL_PROMPT": "0"}


def cmd(args, cwd=None, timeout=90, env=None):
    p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError("Command failed: " + args[0])
    return p.stdout


def properties():
    return dict(line.split("=", 1) for line in cmd([
        "systemctl", "--user", "show", UNIT,
        "--property=LoadState,ActiveState,MainPID,ExecStart"]).splitlines() if "=" in line)


def private_bytes(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise ValueError("Unsafe configuration")
        raw = f.read(65537)
        if len(raw) > 65536:
            raise ValueError("Configuration too large")
        return raw


def matches(props, script):
    pid = props.get("MainPID", "")
    if not pid.isdigit() or int(pid) < 1:
        return False
    try:
        proc = Path("/proc") / pid
        if proc.stat().st_uid != os.getuid():
            return False
        cwd = (proc / "cwd").resolve(strict=True)
        args = [v.decode() for v in (proc / "cmdline").read_bytes().split(b"\0") if v]
        return any((Path(a) if Path(a).is_absolute() else cwd / a).resolve() == script
                   for a in args if a.endswith("orchestrator_service.py"))
    except (OSError, UnicodeError):
        return False


def idle(db):
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as c:
        if c.execute("SELECT COUNT(*) FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')").fetchone()[0]:
            raise ValueError("Worker has running or interrupted tasks")


def has_batch(p):
    db = p / "service-backlog.db"
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as c:
        for (raw,) in c.execute("SELECT payload FROM backlog"):
            if json.loads(raw).get("batch"):
                return True
    arm = p / "scheduled-doc-arm.json"
    return arm.exists() and json.loads(private_bytes(arm)).get("id", "").startswith("HW-SCHEDULED-")


def git(args, cwd=None, timeout=90):
    return cmd(["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=",
                "-c", "http.followRedirects=false", *args], cwd=cwd, timeout=timeout, env=GIT_ENV)


def install(sha):
    if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha) or sha == OLD:
        raise ValueError("Full new commit SHA required")
    home = Path.home().resolve()
    p = home / ".config/hybrid-worker"
    cfg = json.loads(private_bytes(p / "service-config.json"))
    if any(cfg.get(k) is not True for k in ("free_only", "billing_disabled_confirmed")):
        raise ValueError("Free-only configuration required")
    parent = home / ".local/share/hybrid-worker/runtime-upgrade"
    runtime = parent / sha
    current = properties()
    if current.get("ActiveState") == "active" and matches(current, runtime / "orchestrator_service.py"):
        print("Pinned runtime already active.")
        return runtime
    if current.get("ActiveState") != "active" or not matches(current, parent / OLD / "orchestrator_service.py"):
        raise ValueError("Expected previous pinned worker is not active")
    match = re.search(r"path=(/[^ ;}]+)", current.get("ExecStart", ""))
    if not match or not re.fullmatch(r"/[A-Za-z0-9_./+-]*python[0-9.]*", match.group(1)):
        raise ValueError("Cannot identify worker interpreter")
    python = match.group(1)
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(runtime)):
        raise ValueError("Unsupported runtime path")
    db = p / "service-backlog.db"
    idle(db)
    # The worker requires this sandbox. Never substitute an unsandboxed runner.
    cmd(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
         "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
         "--ro-bind-try", "/lib64", "/lib64", "--dev", "/dev", "--proc", "/proc", "/usr/bin/true"])
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not runtime.exists():
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            checkout = Path(tmp) / "checkout"
            git(["clone", "--no-checkout", "--no-tags", REMOTE, str(checkout)], timeout=180)
            git(["fetch", "--no-tags", "origin", sha], cwd=checkout, timeout=180)
            git(["checkout", "--detach", sha], cwd=checkout)
            os.rename(checkout, runtime)
    def clean():
        return (git(["rev-parse", "HEAD"], cwd=runtime).strip() == sha and
                not git(["status", "--porcelain"], cwd=runtime).strip())
    if not clean():
        raise ValueError("Runtime is not clean and pinned")
    git(["merge-base", "--is-ancestor", OLD, sha], cwd=runtime)
    cmd([python, "-B", "-m", "unittest", "test_scheduled_batch", "test_scheduled_doc",
         "test_scheduled_doc_recovery", "test_cp_service", "test_cp_runner", "test_cp_tap_gate",
         "test_parallel_backlog", "test_orchestrator_integration", "test_expansion",
         "test_multi_models", "test_self_queue"], cwd=runtime, timeout=300)
    cmd(["node", "--test", "browser_bridge/auto_core.test.cjs", "browser_bridge/clipboard.test.cjs",
         "browser_bridge/cp003.test.cjs", "browser_bridge/lifecycle.test.cjs",
         "browser_bridge/observer.test.cjs", "browser_bridge/receipts.test.cjs",
         "browser_bridge/test_watch_core.cjs", "browser_bridge/test_worker.cjs"], cwd=runtime, timeout=180)
    if not clean():
        raise ValueError("Tests changed runtime")
    print("Offline regression tests passed.")
    paths = cmd(["systemd-analyze", "--user", "unit-paths"]).splitlines()
    choices = [Path(x) for x in paths if x.endswith("/systemd/user") and Path(x).is_relative_to(home)]
    if not choices:
        raise ValueError("No persistent user unit directory")
    folder = choices[0] / (UNIT + ".d")
    folder.mkdir(parents=True, exist_ok=True)
    override = folder / "zzzzzzz-hybrid-scheduled.conf"
    unit_text = ("[Service]\nWorkingDirectory=" + str(runtime) + "\nExecStart=\nExecStart=" +
                 python + " " + str(runtime / "orchestrator_service.py") + "\n")
    fd = os.open(override, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(unit_text)
        f.flush()
        os.fsync(f.fileno())
    stopped = False
    try:
        cmd(["systemctl", "--user", "daemon-reload"])
        if str(runtime / "orchestrator_service.py") not in properties().get("ExecStart", ""):
            raise ValueError("Runtime override was not applied")
        idle(db)
        stopped = True
        cmd(["systemctl", "--user", "stop", UNIT], timeout=180)
        idle(db)
        cmd(["systemctl", "--user", "start", UNIT], timeout=120)
        for _ in range(3):
            time.sleep(2)
            after = properties()
            if after.get("ActiveState") != "active" or not matches(after, runtime / "orchestrator_service.py"):
                raise RuntimeError("New runtime did not become active")
        print("Scheduled-batch runtime active. Configuration and quotas preserved.")
        return runtime
    except Exception:
        if stopped:
            cmd(["systemctl", "--user", "stop", UNIT], timeout=180)
            # Old code must never process a new batch row or overwrite its Docs slot.
            if has_batch(p):
                raise RuntimeError("New batch state exists. Service stopped for manual recovery")
        if override.exists() and override.read_text() == unit_text:
            override.unlink()
        cmd(["systemctl", "--user", "daemon-reload"])
        if stopped:
            cmd(["systemctl", "--user", "start", UNIT], timeout=120)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("commit")
    args = parser.parse_args()
    runtime = install(args.commit)
    print("Extension directory:", runtime / "browser_bridge")
    print("Batch tasks require a validated scheduled_tasks manifest in cp-config.json.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as e:
        print("Upgrade stopped:", type(e).__name__, str(e) if isinstance(e, ValueError) else "", file=sys.stderr)
        sys.exit(1)
