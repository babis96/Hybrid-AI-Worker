#!/usr/bin/env python3
"""Install only the local Hybrid Worker dashboard UI, with rollback on failure."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.request

RUNTIME_SHA = "6c2875a30f621976fbc7c1ccd755f97f3f0bf2e4"
DASH = "hybrid-worker-dashboard.service"
WORKER = "hybrid-worker.service"
VERSION = "hybrid-worker-dashboard-v5"
REPO = "babis96/Hybrid-AI-Worker"
MANIFEST = {
    'dashboard_ui.py': '52ebb2486da0277613bbcb25cfd2c18535a690cb4e1c76bd11c41a80270b07ef',
    'dashboard_data.py': 'b3ca6f455e01a0789fecff3f55468e7c4ce09f9b7780231455d67a1a860efaa7',
    'dashboard.css': '85fb67dd9474893795d22f6b9a78825f498559463be6cba50b53b68c1c1c54ba',
    'dashboard.js': 'd74a1977d260ab2dbc12a41475372e2c0aa6e8ac9c33d562acebd4c81677b284',
    'test_dashboard_ui.py': 'ada112f01196a02a4c17922291f76c4c6493a8f02edcf490e7a56139da7d267b',
    'test_dashboard_data.py': '904a8da4946db3e7d9b6fa75fffe78fa047d5326254233b43a691a76de73176a',
}

def run(args, cwd=None, timeout=60, env=None):
    r = subprocess.run([str(x) for x in args], cwd=cwd, env=env, text=True, capture_output=True, timeout=timeout)
    if r.returncode:
        detail = (r.stderr or r.stdout).strip()[-1500:]
        raise RuntimeError(f"{Path(str(args[0])).name} failed (exit {r.returncode}): {detail}")
    return r.stdout.strip()


def systemctl(*args, timeout=60):
    return run(["systemctl", "--user", *args], timeout=timeout)


def properties(unit):
    result = systemctl("show", unit, "--all",
                       "--property=LoadState,ActiveState,MainPID,ExecStart,DropInPaths,FragmentPath")
    return dict(line.split("=", 1) for line in result.splitlines() if "=" in line)


def path_list(value):
    return [Path(p) for p in shlex.split(value) if p.startswith("/")]


def safe_path(path):
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(path)):
        raise ValueError("Unsupported service path")
    return str(path)


def interpreter(props):
    match = re.search(r"path=(/[A-Za-z0-9_./+-]*python[0-9.]*)[ ;}]", props.get("ExecStart", ""))
    if not match or not os.access(match[1], os.X_OK):
        raise ValueError("Cannot identify dashboard interpreter")
    return match[1]


def process_matches(props, script):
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


def unit_directory(home):
    paths = path_list(systemctl("show", "--property=UnitPath", "--value"))
    choices = [p for p in paths if str(p).endswith("/systemd/user") and p.is_relative_to(home)
               and ("/.config/" in str(p) or "/.local/share/" in str(p))]
    if not choices:
        raise ValueError("No persistent user systemd unit directory")
    preferred = home / ".config/systemd/user"
    return preferred if preferred in choices else choices[0]


def override_name(names):
    preferred = "zzzzzzzzzzzz-hybrid-dashboard-ui-v5.conf"
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9_.+-]+\.conf", name):
            raise ValueError("Unsupported existing drop-in filename")
    highest = max(names, default="")
    name = preferred if highest < preferred else highest + ".hybrid-dashboard-ui-v5.conf"
    if len(os.fsencode(name)) > 255:
        raise ValueError("Existing drop-in filename is too long")
    return name


def create_override(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.resolve() != path.parent.absolute():
        raise ValueError("Symlinked unit directory")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        path.unlink(missing_ok=True)
        raise


def fetch_files(directory, sha):
    opener = urllib.request.build_opener()
    for name, digest in MANIFEST.items():
        url = f"https://raw.githubusercontent.com/{REPO}/{sha}/hybrid-dashboard/ui-v5/{name}"
        with opener.open(url, timeout=45) as response:
            data = response.read(512001)
        if len(data) > 512000 or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Downloaded file failed SHA256 verification: " + name)
        (directory / name).write_bytes(data)


def verify_files(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Invalid dashboard directory")
    for name, digest in MANIFEST.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Existing dashboard file failed SHA256 verification: " + name)


def prepare(home, sha, python, runtime):
    parent = home / ".local/share/hybrid-worker"
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = parent / ("dashboard-ui-v5-" + sha[:12])
    safe_path(target)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    if target.exists():
        verify_files(target)
    else:
        with tempfile.TemporaryDirectory(prefix="dashboard-ui-v5-", dir=parent) as tmp:
            stage = Path(tmp) / "files"
            stage.mkdir(mode=0o700)
            fetch_files(stage, sha)
            verify_files(stage)
            run([python, "-B", "-m", "unittest", "-q", "test_dashboard_ui", "test_dashboard_data"], cwd=stage, timeout=120, env=env)
            run([python, "-B", stage / "dashboard_ui.py", "--runtime", runtime,
                 "--runtime-sha", RUNTIME_SHA, "--check"], cwd=stage, timeout=180, env=env)
            os.rename(stage, target)
    run([python, "-B", target / "dashboard_ui.py", "--runtime", runtime,
         "--runtime-sha", RUNTIME_SHA, "--check"], cwd=target, timeout=180, env=env)
    print("Offline UI tests and local read-only data check passed.", flush=True)
    return target


def health():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(40):
        try:
            with opener.open("http://127.0.0.1:8765/healthz", timeout=5) as response:
                data = json.loads(response.read(4096))
            if data.get("service") == VERSION and data.get("ready") is True:
                return
        except (OSError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError("New dashboard health check failed")


def install(sha):
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or len(MANIFEST) != 6:
        raise ValueError("Full commit SHA and file manifest required")
    home = Path.home().resolve()
    runtime = home / ".local/share/hybrid-worker/runtime-upgrade" / RUNTIME_SHA
    safe_path(runtime)
    if not runtime.is_dir():
        raise ValueError("Pinned worker runtime is missing")
    before = properties(DASH)
    if before.get("ActiveState") != "active":
        raise ValueError("Current dashboard is not active")
    python = interpreter(before)
    target = prepare(home, sha, python, runtime)
    script = target / "dashboard_ui.py"
    if process_matches(before, script):
        health()
        print("Dashboard already active.")
        return
    old_script = home / ".local/share/hybrid-worker/dashboard-ui-v4-8af07a463b44/dashboard_ui.py"
    if not process_matches(before, old_script):
        raise ValueError("Current dashboard differs from the expected pinned version; no service changed")
    units = unit_directory(home)
    names = {p.name for p in path_list(before.get("DropInPaths", ""))}
    folder = units / (DASH + ".d")
    if folder.is_dir():
        names.update(p.name for p in folder.iterdir() if p.name.endswith(".conf"))
    override = folder / override_name(names)
    text = ("[Service]\nWorkingDirectory=" + safe_path(runtime) + "\nExecStart=\nExecStart=" +
            python + " -B " + safe_path(script) + " --runtime " + safe_path(runtime) +
            " --runtime-sha " + RUNTIME_SHA + "\n")
    created = False
    restart_attempted = False
    try:
        create_override(override, text)
        created = True
        systemctl("daemon-reload")
        effective = properties(DASH)
        if (override not in path_list(effective.get("DropInPaths", "")) or
                str(script) not in effective.get("ExecStart", "")):
            raise ValueError("Dashboard override was not applied")
        restart_attempted = True
        systemctl("restart", DASH, timeout=90)
        health()
        after = properties(DASH)
        if after.get("ActiveState") != "active" or not process_matches(after, script):
            raise RuntimeError("Dashboard process did not stay active")
    except Exception:
        if created:
            override.unlink(missing_ok=True)
            try:
                systemctl("daemon-reload")
            except Exception:
                print("Systemd reload failed during rollback. Inspect the dashboard service.", file=sys.stderr)
        if restart_attempted:
            try:
                systemctl("restart", DASH, timeout=90)
                print("Previous dashboard restored.", file=sys.stderr, flush=True)
            except Exception:
                print("Previous dashboard could not be restarted. Inspect its user service.", file=sys.stderr)
        raise
    print("Dashboard v5 active at http://127.0.0.1:8765/", flush=True)
    print("Worker, credentials and quota history were not changed. No inference sent.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="Full GitHub commit SHA containing the UI files")
    args = parser.parse_args()
    try:
        install(args.commit)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("Dashboard installation stopped:", type(exc).__name__, str(exc), file=sys.stderr)
        print("Inspect: journalctl --user -u hybrid-worker-dashboard.service -n 40 --no-pager", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
