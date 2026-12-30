#!/usr/bin/env python3
"""Install the local dashboard as a separate user service."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import urllib.request

from worker_dashboard import PORT, RUNTIME_SHA, VERSION, verify_runtime

UNIT = "hybrid-worker-dashboard.service"


def systemctl(*args, check=True):
    return subprocess.run(["systemctl", "--user", *args], text=True, capture_output=True,
                          timeout=30, check=check)


def quote_arg(value):
    value = str(value)
    if any(c in value for c in ("\n", "\r", "\0")):
        raise ValueError("invalid service path")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def unit_text(python, script, runtime):
    command = " ".join(quote_arg(x) for x in (python, "-B", script, "--runtime", runtime))
    return ("[Unit]\nDescription=Hybrid Worker local dashboard\n"
            "\n[Service]\nType=simple\nUMask=0077\n"
            "NoNewPrivileges=true\nRestart=on-failure\nRestartSec=5\n"
            "ExecStart=" + command + "\n\n[Install]\nWantedBy=default.target\n")


def put_once(path, data, created):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.resolve() != path.parent.absolute():
        raise ValueError("symlinked install directory")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or f.read() != data:
                raise ValueError("existing installation differs: " + path.name)
        return False
    with os.fdopen(fd, "wb") as f:
        created.append(path)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return True


def wait_ready():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(25):
        try:
            with opener.open(f"http://127.0.0.1:{PORT}/healthz", timeout=3) as response:
                body = json.loads(response.read(4096))
                if body.get("service") == VERSION and body.get("ready") is True:
                    return
        except (OSError, ValueError):
            pass
        time.sleep(1)
    raise RuntimeError("dashboard health check did not pass")


def install(source, expected):
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("invalid source checksum")
    raw = source.read_bytes()
    if len(raw) > 1024 * 1024 or hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("source checksum mismatch")
    home = Path.home().resolve()
    runtime = verify_runtime(home / ".local/share/hybrid-worker/runtime-upgrade" / RUNTIME_SHA)
    script = home / ".local/share/hybrid-worker/dashboard-v1/worker_dashboard.py"
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")).absolute()
    unit = config_home / "systemd/user" / UNIT
    fragment = systemctl("show", UNIT, "--property=FragmentPath", "--value", check=False).stdout.strip()
    if fragment and Path(fragment).resolve() != unit.resolve():
        raise ValueError("service name already belongs to another unit")
    created = []
    unit_new = False
    try:
        put_once(script, raw, created)
        unit_new = put_once(unit, unit_text(Path(sys.executable).resolve(), script, runtime).encode(), created)
        systemctl("daemon-reload")
        systemctl("enable", "--now", UNIT)
        systemctl("is-active", "--quiet", UNIT)
        wait_ready()
    except Exception:
        if unit_new:
            systemctl("disable", "--now", UNIT, check=False)
        for path in reversed(created):
            path.unlink(missing_ok=True)
        systemctl("daemon-reload", check=False)
        raise
    print(f"Dashboard active: http://127.0.0.1:{PORT}/")
    print("Worker service was not restarted. No inference requests were sent.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        install(args.source, args.sha256)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("Dashboard installation failed:", type(exc).__name__, file=sys.stderr)
        print("Inspect: journalctl --user -u " + UNIT + " -n 40 --no-pager", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
