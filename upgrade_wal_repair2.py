#!/usr/bin/env python3
"""Install bounded WAL regression checks and retry the observed repair once."""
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

OLD = "18ba190ec3ec495aab3fe86f08ca1a0cba01e99f"
CURRENT_RUNTIME = "eaa551d337aed1585393b3183cf56f6c1278f7ab"
REMOTE = "https://github.com/babis96/Hybrid-AI-Worker.git"
UNIT = "hybrid-worker.service"


def cmd(args, cwd=None, timeout=60):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError("Command failed: " + args[0])
    return p.stdout


def properties():
    return dict(line.split("=", 1) for line in cmd([
        "systemctl", "--user", "show", UNIT,
        "--property=LoadState,ActiveState,MainPID,ExecStart"]).splitlines() if "=" in line)


def private_read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise ValueError("Unsafe configuration")
        return f.read(65537)


def process_matches(p, script):
    pid = p.get("MainPID", "")
    if not pid.isdigit() or int(pid) < 1:
        return False
    try:
        proc = Path("/proc") / pid
        if proc.stat().st_uid != os.getuid():
            return False
        cwd = (proc / "cwd").resolve(strict=True)
        args = [v.decode("utf-8", "replace") for v in (proc / "cmdline").read_bytes().split(b"\0") if v]
        return any((Path(a) if Path(a).is_absolute() else cwd / a).resolve() == script
                   for a in args if a.endswith("orchestrator_service.py"))
    except OSError:
        return False


def state(db, root):
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=10) as c:
        if c.execute("SELECT COUNT(*) FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')").fetchone()[0]:
            raise ValueError("Queue is busy or interrupted")
        rows = dict(c.execute("SELECT id,state FROM backlog WHERE id IN ('HW-SD-001','HW-SD-002')"))
        raw = c.execute("SELECT result FROM backlog WHERE id='HW-SD-002'").fetchone()
        first = c.execute("SELECT result FROM backlog WHERE id='HW-SD-001'").fetchone()
        if rows != {"HW-SD-001": "PASS", "HW-SD-002": "FAIL"} or not raw or not first:
            raise ValueError("Unexpected seed states")
        failure, passed = json.loads(raw[0]), json.loads(first[0])
        history = c.execute("SELECT 1 FROM self_repair_history WHERE id='HW-SD-002' AND attempt=1").fetchone()
        if (failure.get("status") != "FAIL" or failure.get("repair_attempt") != 1
                or failure.get("candidate", {}).get("status") != "PASS"
                or failure.get("extra", {}).get("status") != "FAIL"
                or failure.get("extra", {}).get("executed") != 4 or not history
                or passed.get("status") != "PASS" or not re.fullmatch(r"[a-f0-9]{40}", passed.get("commit", ""))):
            raise ValueError("Failure does not match the observed repair scope")
        head = cmd(["git", "-C", str(root), "rev-parse", "--verify",
                    "refs/heads/implementation/hw-self-development"]).strip()
        if head != passed["commit"]:
            raise ValueError("Local feature branch advanced")
        return raw[0], head


def migrate(db, raw):
    with sqlite3.connect(db, timeout=10) as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT state,result FROM backlog WHERE id='HW-SD-002'").fetchone() != ("FAIL", raw):
            raise ValueError("Queue changed")
        c.execute("CREATE TABLE IF NOT EXISTS self_repair_history "
                  "(id TEXT NOT NULL, attempt INTEGER NOT NULL, previous_result TEXT NOT NULL, PRIMARY KEY(id,attempt))")
        if not c.execute("SELECT 1 FROM self_repair_history WHERE id='HW-SD-002' AND attempt=1").fetchone():
            raise ValueError("Missing previous repair history")
        c.execute("INSERT INTO self_repair_history VALUES ('HW-SD-002',2,?)", (raw,))
        c.execute("UPDATE backlog SET state='PENDING',token=NULL,result=NULL WHERE id='HW-SD-002'")


def backup(db):
    dest = db.with_name("service-backlog.before-wal-repair-" + str(time.time_ns()) + ".db")
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as src, sqlite3.connect(dest) as dst:
        src.backup(dst)
    return dest


def main(sha):
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or sha in (OLD, CURRENT_RUNTIME):
        raise ValueError("A new pinned runtime commit is required")
    home = Path.home().resolve()
    config = home / ".config/hybrid-worker"
    cfg = json.loads(private_read(config / "service-config.json"))
    root = home / ".local/share/hybrid-worker/self-development" / OLD
    db = config / "service-backlog.db"
    if (cfg.get("self_development_base") != OLD or Path(cfg.get("self_development_root", "")).resolve() != root
            or any(cfg.get(k) is not True for k in ("free_only", "billing_disabled_confirmed", "self_development_enabled"))):
        raise ValueError("Unexpected worker configuration")
    p = properties()
    old_script = home / ".local/share/hybrid-worker/runtime-upgrade" / CURRENT_RUNTIME / "orchestrator_service.py"
    if p.get("ActiveState") != "active" or not process_matches(p, old_script):
        raise ValueError("Expected active pinned worker not found")
    m = re.search(r"path=(/[^ ;}]+)", p.get("ExecStart", ""))
    if not m or not re.fullmatch(r"/[A-Za-z0-9_./+-]*python[0-9.]*", m.group(1)):
        raise ValueError("Cannot identify worker interpreter")
    python = m.group(1)
    state(db, root)
    cmd(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
         "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib", "--ro-bind-try", "/lib64", "/lib64",
         "--dev", "/dev", "--proc", "/proc", "/usr/bin/true"])
    runtime = home / ".local/share/hybrid-worker/runtime-upgrade" / sha
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(runtime)):
        raise ValueError("Unsupported runtime path")
    runtime.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not runtime.exists():
        with tempfile.TemporaryDirectory(dir=runtime.parent) as tmp:
            checkout = Path(tmp) / "checkout"
            git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=",
                   "-c", "http.followRedirects=false"]
            cmd([*git, "clone", "--no-checkout", "--no-tags", REMOTE, str(checkout)], timeout=180)
            cmd([*git, "fetch", "--no-tags", "origin", sha], cwd=checkout, timeout=180)
            cmd([*git, "checkout", "--detach", sha], cwd=checkout)
            os.rename(checkout, runtime)
    if cmd(["git", "rev-parse", "HEAD"], cwd=runtime).strip() != sha or cmd(
            ["git", "status", "--porcelain"], cwd=runtime).strip():
        raise ValueError("Runtime checkout is not clean and pinned")
    cmd([python, "-B", "-m", "unittest", "test_self_development", "test_self_queue",
         "test_provider_dispatch", "test_generic_pipeline"], cwd=runtime, timeout=180)
    paths = cmd(["systemd-analyze", "--user", "unit-paths"]).splitlines()
    choices = [Path(x) for x in paths if x.endswith("/systemd/user") and Path(x).is_relative_to(home)]
    if not choices:
        raise ValueError("No persistent user unit directory")
    folder = choices[0] / (UNIT + ".d")
    folder.mkdir(parents=True, exist_ok=True)
    override = folder / "zzz-hybrid-wal-repair2.conf"
    unit_text = ("[Service]\nWorkingDirectory=" + str(runtime) + "\nExecStart=\nExecStart=" +
                 python + " " + str(runtime / "orchestrator_service.py") + "\n")
    fd = os.open(override, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(unit_text)
        f.flush()
        os.fsync(f.fileno())
    stopped = migrated = started = False
    original = head = None
    try:
        cmd(["systemctl", "--user", "daemon-reload"])
        if str(runtime / "orchestrator_service.py") not in properties().get("ExecStart", ""):
            raise ValueError("Runtime override was not applied")
        state(db, root)
        stopped = True
        cmd(["systemctl", "--user", "stop", UNIT], timeout=120)
        original, head = state(db, root)
        saved = backup(db)
        migrate(db, original)
        migrated = True
        started = True
        cmd(["systemctl", "--user", "start", UNIT], timeout=120)
        for _ in range(20):
            time.sleep(2)
            after = properties()
            if after.get("ActiveState") == "active" and process_matches(after, runtime / "orchestrator_service.py"):
                print("Repair runtime active. HW-SD-002 requeued; previous failure preserved.")
                print("Database backup:", saved)
                print("Check HW_SELF_RESULT:HW-SD-002:REPAIR2 in Google Log.")
                return
        raise RuntimeError("New runtime did not become active")
    except Exception:
        if started:
            cmd(["systemctl", "--user", "stop", UNIT], timeout=120)
            stopped = True
        if migrated:
            current = cmd(["git", "-C", str(root), "rev-parse", "--verify",
                           "refs/heads/implementation/hw-self-development"]).strip()
            with sqlite3.connect(db, timeout=10) as c:
                row = c.execute("SELECT state FROM backlog WHERE id='HW-SD-002'").fetchone()
                if current != head or row != ("PENDING",):
                    raise RuntimeError("Repair advanced; service stopped for reconciliation")
                c.execute("UPDATE backlog SET state='FAIL',result=?,token=NULL WHERE id='HW-SD-002'", (original,))
                c.execute("DELETE FROM self_repair_history WHERE id='HW-SD-002' AND attempt=2")
        if override.exists() and override.read_text() == unit_text:
            override.unlink()
        cmd(["systemctl", "--user", "daemon-reload"])
        if stopped:
            cmd(["systemctl", "--user", "start", UNIT], timeout=120)
        raise


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("Usage: upgrade_wal_repair.py FULL_RUNTIME_COMMIT")
        main(sys.argv[1])
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as e:
        print("Upgrade stopped:", type(e).__name__, str(e) if isinstance(e, ValueError) else "", file=sys.stderr)
        sys.exit(1)
