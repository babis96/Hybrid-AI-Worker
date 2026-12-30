#!/usr/bin/env python3
"""Repair token dashboard installation when earlier systemd drop-ins win."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request

OLD = "03e2c0055b764f2dd6cb4ba20460e91a4bf8bd25"
BASE = "2172228a0c1aef7f8fb1f818446d2ac1b35b43f3"
REMOTE = "https://github.com/babis96/Hybrid-AI-Worker.git"
WORKER = "hybrid-worker.service"
DASH = "hybrid-worker-dashboard.service"
TARGET = "6c2875a30f621976fbc7c1ccd755f97f3f0bf2e4"
OVERRIDE = "zzzzzzzzzz-hybrid-usage-v3.conf"


def command(args, cwd=None, timeout=60, env=None):
    r = subprocess.run([str(x) for x in args], cwd=cwd, env=env, text=True,
                       capture_output=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError("Command failed: " + str(args[0]) + " (exit " + str(r.returncode) + ")")
    return r.stdout.strip()


def systemctl(*args, timeout=60):
    return command(["systemctl", "--user", *args], timeout=timeout)


def properties(unit):
    return dict(line.split("=", 1) for line in systemctl(
        "show", unit, "--all",
        "--property=LoadState,ActiveState,MainPID,ExecStart,FragmentPath,DropInPaths,WorkingDirectory").splitlines()
        if "=" in line)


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
        return any((Path(a) if Path(a).is_absolute() else cwd / a).resolve() == script.resolve()
                   for a in args if a.endswith(".py"))
    except (OSError, UnicodeError):
        return False


def private_config(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Unsafe configuration")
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
            raise ValueError("Worker has running or interrupted tasks. No tasks were changed")
        time.sleep(5)


def git(args, cwd=None, timeout=180):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    return command(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                    "-c", "credential.helper=", "-c", "http.followRedirects=false", *args],
                   cwd=cwd, timeout=timeout, env=env)


def safe_path(path):
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(path)):
        raise ValueError("Unsupported service path")
    return str(path)


def prepare_runtime(parent, sha, python):
    runtime = parent / sha
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not runtime.exists():
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            checkout = Path(tmp) / "checkout"
            git(["clone", "--filter=blob:none", "--no-checkout", "--no-tags", REMOTE, str(checkout)])
            git(["fetch", "--no-tags", "origin", sha], cwd=checkout)
            git(["checkout", "--detach", sha], cwd=checkout)
            os.rename(checkout, runtime)
    def clean():
        return (git(["rev-parse", "HEAD"], cwd=runtime) == sha and
                not git(["status", "--porcelain"], cwd=runtime))
    if not clean():
        raise ValueError("Runtime is not clean and pinned")
    for base in (OLD, BASE):
        git(["merge-base", "--is-ancestor", base, sha], cwd=runtime)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    tests = ["test_usage_meter", "test_multi_models", "test_multi_routing_integration",
             "test_gemini_transport", "test_cp_service", "test_provider_dispatch",
             "test_self_candidate_routing", "test_self_development", "test_groq_transport",
             "test_orchestrator_integration"]
    command([python, "-B", "-m", "unittest", "-q", *tests], cwd=runtime, timeout=360, env=env)
    env["PYTHONPATH"] = str(runtime) + ":" + str(runtime / "hybrid-dashboard")
    command([python, "-B", "-m", "unittest", "-q", "test_worker_dashboard", "test_worker_dashboard_runtime", "test_usage_upgrade"],
            cwd=runtime / "hybrid-dashboard", timeout=120, env=env)
    if not clean():
        raise ValueError("Tests changed runtime")
    print("Offline worker and dashboard regression tests passed.", flush=True)
    return runtime


def path_list(value):
    """systemctl prints path arrays as a whitespace-separated list."""
    return [Path(p) for p in shlex.split(value) if p.startswith("/")]


def override_name(names):
    """Choose a new basename that sorts after every loaded drop-in."""
    preferred = "zzzzzzzzzz-hybrid-usage-v3.conf"
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9_.+-]+\.conf", name):
            raise ValueError("Unsupported existing drop-in filename")
    highest = max(names, default="")
    if highest <= preferred:
        return preferred
    if highest.endswith(".hybrid-usage-v3.conf"):
        return highest
    candidate = highest + ".hybrid-usage-v3.conf"
    if len(os.fsencode(candidate)) > 255:
        raise ValueError("Existing drop-in filename is too long")
    return candidate


def unit_dir(home):
    # Ask the running user manager. The shell's systemd-analyze paths can differ.
    global OVERRIDE
    raw = systemctl("show", "--property=UnitPath", "--value")
    paths = path_list(raw)
    choices = [p for p in paths if str(p).endswith("/systemd/user")
               and p.is_relative_to(home)
               and ("/.config/" in str(p) or "/.local/share/" in str(p))]
    if not choices:
        raise ValueError("No persistent user unit directory in manager UnitPath")
    preferred = home / ".config/systemd/user"
    units = preferred if preferred in choices else choices[0]
    safe_path(units)
    names = set()
    for unit in (WORKER, DASH, "hybrid-worker-cf-canary-v1.service"):
        try:
            props = properties(unit)
        except RuntimeError:
            if unit in (WORKER, DASH):
                raise
            continue
        names.update(p.name for p in path_list(props.get("DropInPaths", "")))
        folder = units / (unit + ".d")
        if folder.is_dir():
            names.update(p.name for p in folder.iterdir() if p.name.endswith(".conf"))
    OVERRIDE = override_name(names)
    print("Systemd drop-in directory:", units, flush=True)
    print("Selected drop-in:", OVERRIDE, flush=True)
    return units


def verify_override(unit, path, script):
    props = properties(unit)
    loaded = path in path_list(props.get("DropInPaths", ""))
    effective = str(script) in props.get("ExecStart", "")
    print(unit, "drop-in:", "loaded" if loaded else "NOT LOADED",
          "command:", "correct" if effective else "NOT EFFECTIVE", flush=True)
    if not loaded or not effective:
        print("Fragment:", props.get("FragmentPath", ""), flush=True)
        print("Loaded drop-ins:", props.get("DropInPaths", ""), flush=True)
        scripts = re.findall(r"/[A-Za-z0-9_./+-]+\.py", props.get("ExecStart", ""))
        print("Effective scripts:", ", ".join(scripts) or "unknown", flush=True)
        raise ValueError("Override not effective for " + unit)


def write_override(path, text):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.resolve() != path.parent.absolute():
        raise ValueError("Symlinked unit directory")
    data = text.encode()
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or f.read() != data:
                raise ValueError("Existing override differs")
        return False
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return True


def dashboard_ready():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(45):
        try:
            with opener.open("http://127.0.0.1:8765/healthz", timeout=3) as r:
                body = json.loads(r.read(4096))
                if body.get("service") == "hybrid-worker-dashboard-v2" and body.get("ready") is True:
                    return
        except (OSError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError("Dashboard health check failed")


def canary_override(units, runtime, python, home, sha):
    """Only adapt the known existing campaign. Never start or reschedule it."""
    unit = "hybrid-worker-cf-canary-v1.service"
    runner = home / ".local/share/hybrid-worker/canary-campaign-v1/runner.py"
    if not runner.is_file():
        return None
    try:
        props = properties(unit)
    except RuntimeError:
        print("Existing canary unit unavailable; it remains unchanged.", flush=True)
        return None
    old = home / ".local/share/hybrid-worker/runtime-upgrade" / OLD
    spec = props.get("ExecStart", "")
    if (props.get("LoadState") != "loaded" or str(runner) not in spec or str(old) not in spec
            or runner.read_bytes() != (runtime / "scheduled_canaries.py").read_bytes()):
        print("Existing canary differs; it will remain unchanged and unmetered.", flush=True)
        return None
    wrapper = runtime / "hybrid-dashboard/meter_canary.py"
    content = ("[Service]\nExecStart=\nExecStart=" + python + " -B " + safe_path(wrapper)
               + " --runtime " + safe_path(old) + " --runner " + safe_path(runner)
               + " --meter-sha " + sha + "\n")
    return units / (unit + ".d") / OVERRIDE, content


def install(sha):
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or sha in (OLD, BASE):
        raise ValueError("Full new commit SHA required")
    home = Path.home().resolve()
    p = home / ".config/hybrid-worker"
    cfg = private_config(p / "service-config.json")
    if any(cfg.get(k) is not True for k in ("free_only", "billing_disabled_confirmed")):
        raise ValueError("Free-only configuration required")
    parent = home / ".local/share/hybrid-worker/runtime-upgrade"
    runtime = parent / sha
    worker_script = runtime / "orchestrator_service.py"
    dash_script = runtime / "hybrid-dashboard/worker_dashboard.py"
    for path in (runtime, worker_script, dash_script):
        safe_path(path)
    worker, dash = properties(WORKER), properties(DASH)
    if (worker.get("ActiveState") == dash.get("ActiveState") == "active" and
            matches(worker, worker_script) and matches(dash, dash_script)):
        dashboard_ready()
        print("Token dashboard and worker already active.")
        return
    if worker.get("ActiveState") != "active" or not matches(worker, parent / OLD / "orchestrator_service.py"):
        raise ValueError("Expected previous pinned worker is not active")
    if dash.get("ActiveState") != "active" or not matches(dash, home / ".local/share/hybrid-worker/dashboard-v1/worker_dashboard.py"):
        raise ValueError("Expected previous local dashboard is not active")
    match = re.search(r"path=(/[A-Za-z0-9_./+-]*python[0-9.]*)[ ;}]", worker.get("ExecStart", ""))
    if not match or not os.access(match[1], os.X_OK):
        raise ValueError("Cannot identify worker interpreter")
    python = match[1]
    backlog = p / "service-backlog.db"
    wait_idle(backlog)
    command(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
             "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
             "--ro-bind-try", "/lib64", "/lib64", "--dev", "/dev", "--proc", "/proc", "/usr/bin/true"])
    print("Preparing pinned runtime and running offline tests.", flush=True)
    runtime = prepare_runtime(parent, sha, python)
    units = unit_dir(home)
    wfile, dfile = (units / (unit + ".d") / OVERRIDE for unit in (WORKER, DASH))
    wtext = ("[Service]\nWorkingDirectory=" + safe_path(runtime) + "\nTimeoutStopSec=20min\n"
             "ExecStart=\nExecStart=" + python + " -B " + safe_path(worker_script) + "\n")
    dtext = ("[Service]\nWorkingDirectory=" + safe_path(runtime) + "\nExecStart=\nExecStart=" +
             python + " -B " + safe_path(dash_script) + " --runtime " + safe_path(runtime) +
             " --runtime-sha " + sha + "\n")
    created = []
    worker_stopped = False
    dash_restarted = False
    try:
        overrides = [(wfile, wtext), (dfile, dtext)]
        canary = canary_override(units, runtime, python, home, sha)
        if canary:
            overrides.append(canary)
        for path, content in overrides:
            if write_override(path, content):
                created.append(path)
        systemctl("daemon-reload")
        verify_override(WORKER, wfile, worker_script)
        verify_override(DASH, dfile, dash_script)
        if canary:
            verify_override("hybrid-worker-cf-canary-v1.service", canary[0],
                            runtime / "hybrid-dashboard/meter_canary.py")
        wait_idle(backlog)
        print("Switching worker after the queue is idle.", flush=True)
        worker_stopped = True
        systemctl("stop", WORKER, timeout=1250)
        if not idle(backlog):
            raise RuntimeError("Worker stopped with interrupted tasks; preserve state for recovery")
        systemctl("start", WORKER, timeout=120)
        for _ in range(3):
            time.sleep(2)
            state = properties(WORKER)
            if state.get("ActiveState") != "active" or not matches(state, worker_script):
                raise RuntimeError("New worker did not stay active")
        dash_restarted = True
        systemctl("restart", DASH, timeout=90)
        dashboard_ready()
        print("Worker and token dashboard active. Quota history and credentials preserved.")
        print("Dashboard: http://127.0.0.1:8765/")
        print("No inference requests were sent by the installer.")
    except Exception:
        if worker_stopped:
            systemctl("stop", WORKER, timeout=1250)
            if not idle(backlog):
                raise RuntimeError("Interrupted tasks present. Worker left stopped for safe recovery") from None
        for path in reversed(created):
            path.unlink(missing_ok=True)
        systemctl("daemon-reload")
        if worker_stopped:
            systemctl("start", WORKER, timeout=120)
        if dash_restarted:
            systemctl("restart", DASH, timeout=90)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", nargs="?", default=TARGET, choices=[TARGET])
    args = parser.parse_args()
    try:
        install(args.commit)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as exc:
        print("Upgrade stopped:", type(exc).__name__, str(exc) if isinstance(exc, (ValueError, RuntimeError)) else "",
              file=sys.stderr)
        print("Inspect: journalctl --user -u hybrid-worker.service -u hybrid-worker-dashboard.service -n 40 --no-pager",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
