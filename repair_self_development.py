#!/usr/bin/env python3
"""Verify the installed worker identity and repair a stale user unit if proven."""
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

SHA = "18ba190ec3ec495aab3fe86f08ca1a0cba01e99f"
UNIT = "hybrid-worker.service"


def cmd(args, timeout=30):
    p = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError("Command failed: " + args[0])
    return p.stdout


def props():
    raw = cmd(["systemctl", "--user", "show", UNIT,
               "--property=LoadState,ActiveState,MainPID,ExecStart"])
    return dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)


def read_private(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise ValueError("Unsafe configuration")
        return f.read(65537)


def identity(p, expected):
    pid = p.get("MainPID", "")
    if not pid.isdigit() or int(pid) < 1:
        return False
    try:
        proc = Path("/proc") / pid
        cwd = (proc / "cwd").resolve(strict=True)
        args = [x.decode("utf-8", "replace") for x in (proc / "cmdline").read_bytes().split(b"\0") if x]
        return any((Path(a) if Path(a).is_absolute() else cwd / a).resolve() == expected
                   for a in args if a.endswith("orchestrator_service.py"))
    except OSError:
        return False


def queue_info(db):
    if not db.exists():
        return False, 0
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10) as c:
        table = bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='self_backoff'").fetchone())
        busy = c.execute("SELECT COUNT(*) FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')").fetchone()[0]
        return table, busy


def same_home(p, home):
    pid = p.get("MainPID", "")
    if not pid.isdigit() or int(pid) < 1:
        raise ValueError("Missing service PID")
    proc = Path("/proc") / pid
    if proc.stat().st_uid != os.getuid():
        raise ValueError("Service process belongs to another user")
    env = (proc / "environ").read_bytes().split(b"\0")
    homes = [x[5:].decode("utf-8", "strict") for x in env if x.startswith(b"HOME=")]
    return bool(homes) and Path(homes[0]).resolve() == home


def report_errors():
    p = subprocess.run(["journalctl", "--user", "-u", UNIT, "--since", "30 minutes ago",
                        "--no-pager", "-o", "cat", "-n", "200"], capture_output=True, text=True, timeout=15)
    print(json.dumps({"recent_self_errors": re.findall(r"Self-development paused: ([A-Za-z_]+)", p.stdout)[-8:],
                      "exception_types": re.findall(r"^([A-Za-z_][A-Za-z_0-9]*(?:Error|Exception)):", p.stdout, re.M)[-8:]}))


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def main():
    home = Path.home().resolve()
    config = home / ".config/hybrid-worker"
    cfg = json.loads(read_private(config / "service-config.json"))
    root = home / ".local/share/hybrid-worker/self-development" / SHA
    if (cfg.get("self_development_base") != SHA or Path(cfg.get("self_development_root", "")).resolve() != root
            or any(cfg.get(k) is not True for k in ("free_only", "billing_disabled_confirmed", "self_development_enabled"))):
        raise ValueError("Pinned free-only installation not confirmed")
    if cmd(["git", "-C", str(root), "rev-parse", "HEAD"]).strip() != SHA:
        raise ValueError("Checkout does not match pinned commit")
    for name in ("orchestrator_service.py", "self_queue.py", "self_development.py"):
        expected = subprocess.run(["git", "-C", str(root), "show", SHA + ":" + name],
                                  capture_output=True, check=True, timeout=30).stdout
        if (root / name).is_symlink() or (root / name).read_bytes() != expected:
            raise ValueError("Installed source differs from pinned commit")
    p = props()
    script = root / "orchestrator_service.py"
    table, busy = queue_info(config / "service-backlog.db")
    unit_matches = str(script) in p.get("ExecStart", "")
    process_matches = identity(p, script)
    home_matches = same_home(p, home)
    print(json.dumps({"unit_matches": unit_matches, "process_matches": process_matches,
                      "home_matches": home_matches, "self_queue_initialized": table, "busy_tasks": busy}), flush=True)
    if not home_matches:
        raise ValueError("Service HOME differs; no change made")
    if unit_matches and process_matches and table:
        print("Pinned worker process and self queue already verified. Check Google Log for task results.")
        return
    if p.get("LoadState") != "loaded" or p.get("ActiveState") != "active" or busy:
        raise ValueError("Service is not active or queue is busy; no change made")
    cmd(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
         "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
         "--ro-bind-try", "/lib64", "/lib64", "--dev", "/dev", "--proc", "/proc", "/usr/bin/true"])
    if unit_matches and process_matches:
        # A pinned process without its initialization table may be stale.
        # Retry once, only while the queue is idle.
        cmd(["systemctl", "--user", "restart", UNIT], timeout=120)
        for _ in range(20):
            time.sleep(2)
            after = props()
            if after.get("ActiveState") == "active" and identity(after, script) and queue_info(config / "service-backlog.db")[0]:
                print("Pinned worker restarted and self queue initialized. Check Google Log.")
                return
        report_errors()
        raise RuntimeError("Self queue did not initialize after one restart")
    m = re.search(r"path=(/[^ ;}]+)", p.get("ExecStart", ""))
    if not m or not re.fullmatch(r"/[A-Za-z0-9_./+-]*python[0-9.]*", m.group(1)):
        raise ValueError("Cannot identify existing Python interpreter")
    python = m.group(1)
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(root)):
        raise ValueError("Unsupported installation path")
    paths = cmd(["systemd-analyze", "--user", "unit-paths"]).splitlines()
    choices = [Path(x) for x in paths if x.endswith("/systemd/user") and Path(x).is_relative_to(home)]
    if not choices:
        raise ValueError("Cannot identify persistent user unit directory")
    folder = choices[0] / (UNIT + ".d")
    folder.mkdir(parents=True, exist_ok=True)
    override = folder / "99-self-development-repair.conf"
    unit_text = "[Service]\nWorkingDirectory=" + str(root) + "\nExecStart=\nExecStart=" + python + " " + str(script) + "\n"
    write_new(override, unit_text)
    restart_attempted = False
    try:
        cmd(["systemctl", "--user", "daemon-reload"])
        if str(script) not in props().get("ExecStart", ""):
            raise ValueError("Override was not applied")
        if queue_info(config / "service-backlog.db")[1]:
            raise ValueError("Queue became busy")
        restart_attempted = True
        cmd(["systemctl", "--user", "restart", UNIT], timeout=120)
        for _ in range(20):
            time.sleep(2)
            after = props()
            if after.get("ActiveState") == "active" and identity(after, script) and queue_info(config / "service-backlog.db")[0]:
                print("Pinned worker process and self queue verified. Check Google Log for task results.")
                return
        raise RuntimeError("New worker did not initialize")
    except Exception:
        if override.exists() and override.read_text() == unit_text:
            override.unlink()
        cmd(["systemctl", "--user", "daemon-reload"])
        if restart_attempted:
            cmd(["systemctl", "--user", "restart", UNIT], timeout=120)
        report_errors()
        raise


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as e:
        print("Repair stopped:", type(e).__name__, str(e) if isinstance(e, ValueError) else "", file=sys.stderr)
        sys.exit(1)
