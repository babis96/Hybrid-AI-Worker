#!/usr/bin/env python3
"""Install the pinned expansion runtime with accounting-preserving rollback."""
import argparse
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

OLD = "b290da8e1a0ee88549b7acc07219291dd175d091"
BASE = "18ba190ec3ec495aab3fe86f08ca1a0cba01e99f"
REMOTE = "https://github.com/babis96/Hybrid-AI-Worker.git"
UNIT = "hybrid-worker.service"


def cmd(args, cwd=None, timeout=90):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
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


def private_config(path):
    return json.loads(private_bytes(path))


def atomic_write(path, data):
    import tempfile
    fd, name = tempfile.mkstemp(prefix=".expansion-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        d = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def backup(path, data):
    dest = path.with_name("service-config.before-expansion-" + str(time.time_ns()) + ".json")
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return dest


def matches(properties_, script):
    pid = properties_.get("MainPID", "")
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
            raise ValueError("Worker has running or interrupted tasks; retry after they finish")


def install(sha, slots=2):
    import tempfile
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or sha == OLD:
        raise ValueError("Full new commit SHA required")
    home = Path.home().resolve()
    p = home / ".config/hybrid-worker"
    if type(slots) is not int or slots not in (1, 2):
        raise ValueError("Invalid self parallelism")
    config_path = p / "service-config.json"
    original = private_bytes(config_path)
    cfg = json.loads(original)
    root = home / ".local/share/hybrid-worker/self-development" / BASE
    if (cfg.get("self_development_base") != BASE or
            Path(cfg.get("self_development_root", "")).resolve() != root or
            any(cfg.get(k) is not True for k in ("free_only", "billing_disabled_confirmed", "self_development_enabled"))):
        raise ValueError("Unexpected worker configuration")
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
    cmd(["curl", "--version"])
    cmd(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
         "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64",
         "--dev", "/dev", "--proc", "/proc", "/usr/bin/true"])
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not runtime.exists():
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            checkout = Path(tmp) / "checkout"
            git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=",
                   "-c", "http.followRedirects=false"]
            cmd([*git, "clone", "--filter=blob:none", "--no-checkout", "--no-tags", REMOTE, str(checkout)], timeout=180)
            cmd([*git, "fetch", "--no-tags", "origin", sha], cwd=checkout, timeout=180)
            cmd([*git, "checkout", "--detach", sha], cwd=checkout)
            os.rename(checkout, runtime)
    if cmd(["git", "rev-parse", "HEAD"], cwd=runtime).strip() != sha or cmd(
            ["git", "status", "--porcelain"], cwd=runtime).strip():
        raise ValueError("Runtime is not clean and pinned")
    cmd([python, "-B", "-m", "unittest", "test_multi_models", "test_upgrade_multi_models", "test_provider_dispatch",
         "test_self_development", "test_self_queue", "test_generic_pipeline", "test_bulk_enroll_free",
         "test_groq_transport", "test_expansion", "test_upgrade_expansion"], cwd=runtime, timeout=300)
    print("Offline regression tests passed.")
    paths = cmd(["systemd-analyze", "--user", "unit-paths"]).splitlines()
    choices = [Path(x) for x in paths if x.endswith("/systemd/user") and Path(x).is_relative_to(home)]
    if not choices:
        raise ValueError("No persistent user unit directory")
    folder = choices[0] / (UNIT + ".d")
    folder.mkdir(parents=True, exist_ok=True)
    override = folder / "zzzzzz-hybrid-expansion.conf"
    unit_text = ("[Service]\nWorkingDirectory=" + str(runtime) + "\nExecStart=\nExecStart=" +
                 python + " " + str(runtime / "orchestrator_service.py") + "\n")
    fd = os.open(override, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(unit_text)
        f.flush()
        os.fsync(f.fileno())
    stopped = False
    written = None
    try:
        cmd(["systemctl", "--user", "daemon-reload"])
        if str(runtime / "orchestrator_service.py") not in properties().get("ExecStart", ""):
            raise ValueError("Runtime override was not applied")
        idle(db)
        stopped = True
        cmd(["systemctl", "--user", "stop", UNIT], timeout=180)
        idle(db)
        if private_bytes(config_path) != original:
            raise ValueError("Configuration changed during upgrade")
        updated = dict(cfg, self_parallelism=slots)
        if updated != cfg:
            backup_path = backup(config_path, original)
            written = (json.dumps(updated, indent=2) + "\n").encode()
            atomic_write(config_path, written)
            print("Configuration backup:", backup_path)
        cmd(["systemctl", "--user", "start", UNIT], timeout=120)
        for _ in range(12):
            time.sleep(2)
            after = properties()
            if after.get("ActiveState") == "active" and matches(after, runtime / "orchestrator_service.py"):
                print("Expansion runtime active. Existing queue and local feature ref preserved.")
                return runtime
        raise RuntimeError("New runtime did not become active")
    except Exception:
        if stopped:
            cmd(["systemctl", "--user", "stop", UNIT], timeout=180)
            # Do not restart the old runtime until its quota history is synchronized.
            cmd([python, "-B", "-c", "from pathlib import Path; from unified_budget import export_legacy; "
                 "import sys; export_legacy(Path(sys.argv[1]))", str(p)], cwd=runtime, timeout=180)
        if written is not None:
            if private_bytes(config_path) != written:
                raise ValueError("Configuration changed during rollback")
            atomic_write(config_path, original)
        if override.exists() and override.read_text() == unit_text:
            override.unlink()
        cmd(["systemctl", "--user", "daemon-reload"])
        if stopped:
            cmd(["systemctl", "--user", "start", UNIT], timeout=120)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("commit")
    parser.add_argument("--configure", action="store_true")
    parser.add_argument("--serial", action="store_true", help="keep self-development in one slot")
    args = parser.parse_args()
    runtime = install(args.commit, slots=1 if args.serial else 2)
    if args.configure:
        if not sys.stdin.isatty():
            raise ValueError("Interactive terminal required for configuration")
        subprocess.run([sys.executable, "-B", str(runtime / "configure_multi_models.py")], check=True)
    print("Status:", sys.executable, str(runtime / "multi_models.py"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as e:
        print("Upgrade stopped:", type(e).__name__, str(e) if isinstance(e, ValueError) else "", file=sys.stderr)
        sys.exit(1)

