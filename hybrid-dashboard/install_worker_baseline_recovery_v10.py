#!/usr/bin/env python3
"""Install the pinned local worker controls with a graceful switch and rollback."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid

REPO = "https://github.com/babis96/Hybrid-AI-Worker.git"
BASE = "4ea134b5f98cafa11f088df7d55b446f703496a9"
PREVIOUS_RUNTIME = "7cfad0060d81282fe42abb807cb9d1fadb5112eb"
WORKER = "hybrid-worker.service"
DASH = "hybrid-worker-dashboard.service"
CANARY = "hybrid-worker-cf-canary-v1.service"
TIMER = "hybrid-worker-cf-canary-v1.timer"
VERSION = "hybrid-worker-dashboard-v6"


def run(args, cwd=None, timeout=60, env=None, check=True):
    r = subprocess.run([str(x) for x in args], cwd=cwd, env=env, text=True,
                       capture_output=True, timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"{Path(str(args[0])).name} failed ({r.returncode}): " +
                           (r.stderr or r.stdout).strip()[-1200:])
    return r.stdout.strip()


def systemctl(*args, timeout=60, check=True):
    return run(["systemctl", "--user", *args], timeout=timeout, check=check)


def sandbox_preflight():
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise ValueError("Worker sandbox requires bwrap")
    try:
        run([bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
             "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
             "--ro-bind-try", "/lib64", "/lib64", "--tmpfs", "/tmp", "--dev", "/dev",
             "--proc", "/proc", "--chdir", "/tmp", "/usr/bin/python3", "-B", "-c", "pass"], timeout=20)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        raise ValueError("Worker sandbox unavailable. Services were left unchanged") from None


def props(unit):
    raw = systemctl("show", unit, "--all",
                    "--property=LoadState,ActiveState,MainPID,ExecStart,DropInPaths,FragmentPath", check=False)
    return dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)


def safe(path):
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(path)):
        raise ValueError("Unsupported service path")
    return str(path)


def interpreter(p):
    m = re.search(r"path=(/[A-Za-z0-9_./+-]*python[0-9.]*)[ ;}]", p.get("ExecStart", ""))
    if not m or not os.access(m[1], os.X_OK):
        raise ValueError("Cannot identify worker interpreter")
    return m[1]


def script_in(p, script):
    return safe(script) in p.get("ExecStart", "")


def process_matches(p, script):
    pid = p.get("MainPID", "")
    if not pid.isdigit() or int(pid) < 1:
        return False
    try:
        proc = Path("/proc") / pid
        if proc.stat().st_uid != os.getuid():
            return False
        cwd = (proc / "cwd").resolve(strict=True)
        args = [v.decode() for v in (proc / "cmdline").read_bytes().split(b"\0") if v]
        return any((Path(a) if Path(a).is_absolute() else cwd / a).resolve() == script.resolve()
                   for a in args if a.endswith(".py"))
    except (OSError, UnicodeError):
        return False


def paths(value):
    return [Path(p) for p in shlex.split(value) if p.startswith("/")]


def unit_directory(home):
    raw = systemctl("show", "--property=UnitPath", "--value")
    choices = [p for p in paths(raw) if str(p).endswith("/systemd/user") and p.is_relative_to(home)
               and ("/.config/" in str(p) or "/.local/share/" in str(p))]
    if not choices:
        raise ValueError("No persistent user systemd directory")
    preferred = home / ".config/systemd/user"
    return preferred if preferred in choices else choices[0]


def override_path(units, unit, prop):
    folder = units / (unit + ".d")
    names = {p.name for p in paths(prop.get("DropInPaths", ""))}
    if folder.is_dir():
        names.update(p.name for p in folder.iterdir() if p.name.endswith(".conf"))
    if any(not re.fullmatch(r"[A-Za-z0-9_.+-]+\.conf", n) for n in names):
        raise ValueError("Unsupported drop-in filename")
    base = "zzzzzzzzzzzz-hybrid-control-v6.conf"
    last = max(names, default="")
    name = base if last < base else last + ".control-v6.conf"
    if len(os.fsencode(name)) > 255:
        raise ValueError("Drop-in filename is too long")
    return folder / name


def write_new(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.resolve() != path.parent.absolute():
        raise ValueError("Symlinked unit directory")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content); f.flush(); os.fsync(f.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise


def git(args, cwd=None, timeout=180):
    env = {k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    return run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                "-c", "credential.helper=", "-c", "http.followRedirects=false", *args],
               cwd=cwd, timeout=timeout, env=env)


def verify_runtime(path, sha):
    if path.is_symlink() or git(["rev-parse", "HEAD"], path) != sha:
        raise ValueError("Runtime commit mismatch")
    if git(["status", "--porcelain", "--untracked-files=all"], path) or git(["clean", "-ndx"], path):
        raise ValueError("Runtime has local changes")
    header = git(["cat-file", "-p", sha], path).split("\n\n", 1)[0].splitlines()
    if [line[7:] for line in header if line.startswith("parent ")] != [BASE]:
        raise ValueError("Unexpected runtime parent")


def prepare(parent, sha, python, config):
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = parent / sha
    safe(target)
    if target.exists():
        verify_runtime(target, sha)
    else:
        with tempfile.TemporaryDirectory(prefix="reliability-v7-", dir=parent) as tmp:
            stage = Path(tmp) / "runtime"
            stage.mkdir(mode=0o700)
            git(["init", "--quiet"], stage)
            git(["remote", "add", "origin", REPO], stage)
            git(["fetch", "--depth=1", "--no-tags", "origin", sha], stage, timeout=300)
            git(["checkout", "--detach", "--quiet", "FETCH_HEAD"], stage)
            verify_runtime(stage, sha)
            os.rename(stage, target)
    env = {k:v for k,v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    run([python, "-B", "-m", "unittest", "-q", "test_worker_control", "test_control_routing",
         "test_orchestrator_integration", "test_multi_routing_integration", "test_self_development",
         "test_self_candidate_routing", "test_cp_service", "test_worker_diagnostics",
         "test_real_dispatch_feedback", "test_self_feedback_v9", "test_self_baseline_repair"], cwd=target, timeout=300, env=env)
    run([python, "-B", "-m", "unittest", "-q", "test_install_worker_reliability_v7", "test_install_worker_baseline_recovery_v10"],
        cwd=target / "hybrid-dashboard", timeout=120, env=env)
    ui = target / "hybrid-dashboard/control-v6"
    run([python, "-B", "-m", "unittest", "-q", "test_control_ui", "test_dashboard_ui",
         "test_dashboard_data"], cwd=ui, timeout=180, env=env)
    run([python, "-B", ui / "dashboard_ui.py", "--runtime", target, "--runtime-sha", sha, "--check"],
        cwd=ui, timeout=180, env=env)
    verify_runtime(target, sha)
    print("Offline worker and dashboard checks passed.", flush=True)
    return target


def private_config(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe worker configuration")
        raw = f.read(65537)
        if len(raw) > 65536:
            raise ValueError("Configuration too large")
    return json.loads(raw)


def idle(path):
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        return db.execute("SELECT COUNT(*) FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')").fetchone()[0] == 0


def wait_idle(path, seconds=300):
    deadline = time.monotonic() + seconds
    while not idle(path):
        if time.monotonic() >= deadline:
            raise ValueError("Running or interrupted tasks remain. No tasks were changed")
        time.sleep(5)


def backup(path, home):
    folder = home / ".local/state/hybrid-worker/control-v6/backups"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = folder / (time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:8] + ".db")
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(dest)) as dst:
            src.backup(dst)
    print("Queue backup:", dest, flush=True)


def verify_override(unit, path, script):
    p = props(unit)
    if path not in paths(p.get("DropInPaths", "")) or not script_in(p, script):
        raise ValueError("Systemd override not effective for " + unit)


def wait_healthy(worker_script, dash_script, dbpath):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(45):
        try:
            w, d = props(WORKER), props(DASH)
            if (w.get("ActiveState") == d.get("ActiveState") == "active" and
                process_matches(w, worker_script) and process_matches(d, dash_script)):
                with opener.open("http://127.0.0.1:8765/healthz", timeout=5) as r:
                    health = json.loads(r.read(4096))
                with opener.open("http://127.0.0.1:8765/api/control", timeout=30) as r:
                    control = json.loads(r.read(1048576))
                if health.get("service") == VERSION and health.get("ready") and type(control.get("revision")) is int:
                    return
        except (OSError, ValueError, RuntimeError):
            pass
        time.sleep(2)
    raise RuntimeError("Worker or dashboard health check failed")


def canary_shape(args, spec):
    """Describe command shape without exposing arguments or environment values."""
    names = {"control_canary.py", "meter_canary.py", "runner.py"}
    name = Path(args[2]).name if len(args) >= 3 else ""
    fields = ("--runtime", "--runner", "--control-sha", "--meter-sha", "--tick")
    return json.dumps({"argv_parsed": bool(args), "wrapper": name if name in names else "other",
                       "python_B": len(args) > 1 and args[1] == "-B",
                       "flags": [flag for flag in fields if flag in spec]}, sort_keys=True)


def canary_override(units, home, runtime, python, sha):
    """Adapt only the reviewed finite campaign. Never start or reschedule it."""
    timer, unit = props(TIMER), props(CANARY)
    if unit.get("LoadState") != "loaded":
        if timer.get("ActiveState") == "active":
            raise ValueError("Active canary timer has no recognized service")
        return None

    spec = unit.get("ExecStart", "")
    match = re.search(r"argv\[\]=(.*?)(?:\s+;|$)", spec)
    try:
        args = shlex.split(match[1]) if match else []
    except ValueError:
        args = []
    active = timer.get("ActiveState") == "active" or unit.get("ActiveState") in ("active", "activating")
    if len(args) < 3 or args[1] != "-B" or not args[0].startswith("/"):
        if active:
            raise ValueError("Unrecognized active canary command; left unchanged " + canary_shape(args, spec))
        return None

    old = home / ".local/share/hybrid-worker/runtime-upgrade/03e2c0055b764f2dd6cb4ba20460e91a4bf8bd25"
    runner = home / ".local/share/hybrid-worker/canary-campaign-v1/runner.py"
    wrapper = Path(args[2])
    if args[2] == str(runner) and args[3:] == ["--tick", "--runtime", str(old)]:
        recognized = True
    else:
        flag = {"control_canary.py": "--control-sha", "meter_canary.py": "--meter-sha"}.get(wrapper.name)
        commit = args[8] if len(args) == 9 else ""
        expected = home / ".local/share/hybrid-worker/runtime-upgrade" / commit / "hybrid-dashboard" / wrapper.name
        recognized = bool(
            flag and re.fullmatch(r"[a-f0-9]{40}", commit) and wrapper == expected
            and args[3:8] == ["--runtime", str(old), "--runner", str(runner), flag]
        )
        if recognized:
            previous = expected.parents[1]
            try:
                recognized = (previous.resolve(strict=True) == previous
                              and git(["rev-parse", "HEAD"], previous) == commit
                              and wrapper.read_bytes() == (runtime / "hybrid-dashboard" / wrapper.name).read_bytes())
            except (OSError, RuntimeError, subprocess.SubprocessError):
                recognized = False
    if not recognized:
        if active:
            raise ValueError("Unrecognized active canary wrapper or arguments; left unchanged " + canary_shape(args, spec))
        return None
    if runner.resolve(strict=True) != runner or runner.read_bytes() != (runtime / "scheduled_canaries.py").read_bytes():
        raise ValueError("Existing canary runner differs from reviewed source")
    old_sha = old.name
    if (old.resolve(strict=True) != old or git(["rev-parse", "HEAD"], old) != old_sha
            or git(["status", "--porcelain", "--untracked-files=no"], old)):
        raise ValueError("Unexpected or modified canary runtime")
    script = runtime / "hybrid-dashboard/control_canary.py"
    content = ("[Service]\nExecStart=\nExecStart=" + python + " -B " + safe(script) +
               " --runtime " + safe(old) + " --runner " + safe(runner) + " --control-sha " + sha + "\n")
    return override_path(units, CANARY, unit), content, script


def install(sha):
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or sha == BASE:
        raise ValueError("Full new commit SHA required")
    os.umask(0o077)
    home = Path.home().resolve()
    config = home / ".config/hybrid-worker"
    cfg = private_config(config / "service-config.json")
    if any(cfg.get(k) is not True for k in ("free_only", "billing_disabled_confirmed")):
        raise ValueError("Free-only configuration required")
    parent = home / ".local/share/hybrid-worker/runtime-upgrade"
    runtime = parent / sha
    worker_script = runtime / "orchestrator_service.py"
    dash_script = runtime / "hybrid-dashboard/control-v6/dashboard_ui.py"
    worker, dash = props(WORKER), props(DASH)
    if (worker.get("ActiveState") == dash.get("ActiveState") == "active" and
            process_matches(worker, worker_script) and process_matches(dash, dash_script)):
        wait_healthy(worker_script, dash_script, config / "service-backlog.db")
        print("Control dashboard already active.", flush=True)
        print(run([interpreter(worker), "-B", runtime / "self_baseline_requeue.py"], timeout=300), flush=True)
        return
    old_scripts = [Path(p) for p in re.findall(r"/[A-Za-z0-9_./+-]+\.py", worker.get("ExecStart", ""))]
    old_dash = [Path(p) for p in re.findall(r"/[A-Za-z0-9_./+-]+\.py", dash.get("ExecStart", ""))]
    if (worker.get("ActiveState") != "active" or dash.get("ActiveState") != "active"
        or not any(p == parent / PREVIOUS_RUNTIME / "orchestrator_service.py" and
                   process_matches(worker, p) for p in old_scripts)
        or not any(p == parent / PREVIOUS_RUNTIME / "hybrid-dashboard/control-v6/dashboard_ui.py"
                   and process_matches(dash, p)
                   for p in old_dash)):
        raise ValueError("Current worker or dashboard differs from the expected local services")
    python = interpreter(worker)
    sandbox_preflight()
    backlog = config / "service-backlog.db"
    wait_idle(backlog)
    print("Preparing pinned runtime and offline tests.", flush=True)
    runtime = prepare(parent, sha, python, config)
    units = unit_directory(home)
    wfile, dfile = override_path(units, WORKER, worker), override_path(units, DASH, dash)
    wtext = ("[Service]\nWorkingDirectory=" + safe(runtime) + "\nTimeoutStopSec=20min\nExecStart=\nExecStart=" +
             python + " -B " + safe(worker_script) + "\n")
    dtext = ("[Service]\nWorkingDirectory=" + safe(runtime) + "\nExecStart=\nExecStart=" +
             python + " -B " + safe(dash_script) + " --runtime " + safe(runtime) + " --runtime-sha " + sha + "\n")
    overrides = [(wfile, wtext, worker_script), (dfile, dtext, dash_script)]
    canary = canary_override(units, home, runtime, python, sha)
    if canary:
        overrides.append(canary)
    created = []
    stopping = dash_restarted = False
    try:
        for unit_path, content, script in overrides:
            write_new(unit_path, content)
            created.append(unit_path)
        systemctl("daemon-reload")
        for (path, _, script), unit in zip(overrides, (WORKER, DASH, CANARY)):
            verify_override(unit, path, script)
        wait_idle(backlog)
        print("Stopping worker gracefully and backing up the queue.", flush=True)
        stopping = True
        systemctl("stop", WORKER, timeout=1250)
        if not idle(backlog):
            raise RuntimeError("Interrupted work requires safe recovery")
        backup(backlog, home)
        systemctl("start", WORKER, timeout=120)
        dash_restarted = True
        systemctl("restart", DASH, timeout=90)
        wait_healthy(worker_script, dash_script, backlog)
        print("Worker control dashboard active at http://127.0.0.1:8765/manage", flush=True)
        print("Credentials and quota history preserved. Installer sent no inference requests.", flush=True)
        try:
            print(run([python, "-B", runtime / "diagnose_worker_reliability.py"], timeout=90), flush=True)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            print("Read-only diagnostics unavailable; run diagnose_worker_reliability.py from the pinned runtime.",
                  file=sys.stderr, flush=True)
    except Exception:
        if stopping:
            systemctl("stop", WORKER, timeout=1250)
            if not idle(backlog):
                raise RuntimeError("Interrupted work present. Worker left stopped for safe recovery") from None
        for path in reversed(created):
            path.unlink(missing_ok=True)
        systemctl("daemon-reload")
        if stopping:
            systemctl("start", WORKER, timeout=120)
        if dash_restarted:
            systemctl("restart", DASH, timeout=90)
        print("Previous service overrides restored.", file=sys.stderr, flush=True)
        raise
    try:
        print(run([python, "-B", runtime / "self_baseline_requeue.py"], timeout=300), flush=True)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        raise RuntimeError("New runtime is active; guarded recovery was not applied. Inspect the worker state") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    args = parser.parse_args()
    try:
        install(args.commit)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print("Control installation stopped:", type(exc).__name__, str(exc), file=sys.stderr)
        print("Inspect: journalctl --user -u hybrid-worker.service -u hybrid-worker-dashboard.service -n 40 --no-pager",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
