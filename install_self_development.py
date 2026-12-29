#!/usr/bin/env python3
"""Install a pinned self-development build alongside the existing user service."""
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

UNIT = "hybrid-worker.service"
REMOTE = "https://github.com/babis96/Hybrid-AI-Worker.git"


def command(args, *, cwd=None, timeout=60):
    p = subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError("Command failed: " + str(args[0]) + " (exit " + str(p.returncode) + ")")
    return p.stdout


def private_read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise ValueError("Unsafe private file")
        value = f.read(65537)
        if len(value) > 65536:
            raise ValueError("Private file too large")
        return value


def atomic_write(path, data):
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def properties():
    raw = command(["systemctl", "--user", "show", UNIT,
                   "--property=LoadState,ActiveState,ExecStart,MainPID"])
    return dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)


def idle(db):
    if not db.exists():
        return
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10) as c:
        if c.execute("SELECT COUNT(*) FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')").fetchone()[0]:
            raise ValueError("Worker has a running or interrupted task; retry after it settles")


def main(sha):
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("A full pinned commit is required")
    home = Path.home()
    config = home / ".config/hybrid-worker"
    s = config.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != 0o700:
        raise ValueError("Unsafe configuration directory")
    cfgpath = config / "service-config.json"
    original = private_read(cfgpath)
    cfg = json.loads(original)
    if cfg.get("free_only") is not True or cfg.get("billing_disabled_confirmed") is not True:
        raise ValueError("Existing free-only configuration is required")
    if not private_read(config / "gemini.key").strip():
        raise ValueError("Existing Gemini key is required")
    p = properties()
    if p.get("LoadState") != "loaded" or p.get("ActiveState") != "active":
        raise ValueError("Existing active user service is required")
    m = re.search(r"path=(/[^ ;}]+)", p.get("ExecStart", ""))
    if not m or not re.fullmatch(r"/[A-Za-z0-9_./+-]*python[0-9.]*", m.group(1)):
        raise ValueError("Cannot identify existing Python interpreter")
    python = m.group(1)
    if "orchestrator_service.py" not in p["ExecStart"]:
        raise ValueError("Unrecognized service command")
    idle(config / "service-backlog.db")
    # Check the same sandbox the worker will use before modifying any service.
    command(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
             "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
             "--ro-bind-try", "/lib64", "/lib64", "--dev", "/dev", "--proc", "/proc",
             "/usr/bin/true"])
    root = home / ".local/share/hybrid-worker/self-development" / sha
    override = home / ".config/systemd/user" / (UNIT + ".d") / "90-self-development.conf"
    for path in (root, override):
        if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(path)):
            raise ValueError("Unsupported service path")
    if override.exists() or override.is_symlink():
        raise ValueError("Self-development override already exists; inspect it before reinstalling")
    root.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not root.exists():
        with tempfile.TemporaryDirectory(dir=root.parent) as temp:
            checkout = Path(temp) / "checkout"
            git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=",
                   "-c", "http.followRedirects=false"]
            command([*git, "clone", "--no-checkout", "--no-tags", REMOTE, str(checkout)], timeout=180)
            command([*git, "fetch", "--no-tags", "origin", sha], cwd=checkout, timeout=180)
            command([*git, "checkout", "--detach", sha], cwd=checkout)
            if command(["git", "rev-parse", "HEAD"], cwd=checkout).strip() != sha:
                raise ValueError("Commit mismatch")
            os.rename(checkout, root)
    if command(["git", "rev-parse", "HEAD"], cwd=root).strip() != sha or command(
            ["git", "status", "--porcelain"], cwd=root).strip():
        raise ValueError("Deployment checkout is not clean and pinned")
    print(command([python, "-B", "-m", "unittest", "-v", "test_self_development",
                   "test_provider_dispatch", "test_generic_pipeline",
                   "test_install_self_development", "test_self_queue"], cwd=root, timeout=180))
    # Python's unittest writes its summary to stderr, so success is also printed explicitly.
    print("Offline regression tests passed.")
    cfg.update(self_development_enabled=True, self_development_root=str(root),
               self_development_base=sha, self_catalog_remote_enabled=True, self_log_enabled=True)
    backup = config / ("service-config.before-self-" + str(time.time_ns()) + ".json")
    atomic_write(backup, original)
    override.parent.mkdir(parents=True, exist_ok=True)
    unit_text = ("[Service]\nWorkingDirectory=" + str(root) + "\nExecStart=\nExecStart=" +
                 python + " " + str(root / "orchestrator_service.py") + "\n")
    idle(config / "service-backlog.db")
    try:
        atomic_write(cfgpath, json.dumps(cfg, indent=2) + "\n")
        atomic_write(override, unit_text)
        command(["systemctl", "--user", "daemon-reload"])
        command(["systemctl", "--user", "restart", UNIT], timeout=120)
        time.sleep(3)
        after = properties()
        if after.get("ActiveState") != "active" or not after.get("MainPID", "").isdigit() or int(after["MainPID"]) < 1:
            raise RuntimeError("Service did not remain active")
    except Exception:
        atomic_write(cfgpath, original)
        if override.exists() and override.read_text() == unit_text:
            override.unlink()
        command(["systemctl", "--user", "daemon-reload"])
        command(["systemctl", "--user", "restart", UNIT], timeout=120)
        raise
    print("Service active; PID", after["MainPID"], "pinned commit", sha)
    print("Configuration backup:", backup)
    print("Self-development enabled. Check the Google Log for actual task results.")


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("Usage: install_self_development.py FULL_COMMIT_SHA")
        main(sys.argv[1])
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as e:
        print("Installation stopped:", e, file=sys.stderr)
        sys.exit(1)
