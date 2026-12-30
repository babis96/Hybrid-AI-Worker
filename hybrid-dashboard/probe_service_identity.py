import json
import os
import re
import subprocess
from pathlib import Path

root = Path.home().resolve() / ".local/share/hybrid-worker/runtime-upgrade"
pins = {
    "v10": "d8b3a295fc07c0f2e5ccb8f7387d5761ae4fa44f",
    "v11": "2f30e917a4f274b347036002131acf50dfbf948f",
    "v12": "4898f2f19aed03318d36d4b3f667d3c424284635",
}
units = {
    "hybrid-worker.service": "orchestrator_service.py",
    "hybrid-worker-dashboard.service": "hybrid-dashboard/control-v6/dashboard_ui.py",
}

def label(path):
    name = path.name if re.fullmatch(r"[A-Za-z0-9_.+-]+", path.name) else "other"
    try:
        parts = path.relative_to(root).parts
        if parts and re.fullmatch(r"[a-f0-9]{40}", parts[0]):
            return parts[0] + "/" + name
    except ValueError:
        pass
    return "<outside-runtime>/" + name

for unit, suffix in units.items():
    try:
        result = subprocess.run(
            ["systemctl", "--user", "show", unit, "--all",
             "--property=LoadState,ActiveState,MainPID,ExecStart"],
            text=True, capture_output=True, timeout=20,
        )
        props = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        configured = [Path(p) for p in re.findall(
            r"/[A-Za-z0-9_./+-]+\.py", props.get("ExecStart", ""))]
        pid = props.get("MainPID", "")
        scripts, error, same_uid = [], None, None
        if pid.isdigit() and int(pid) > 0:
            try:
                proc = Path("/proc") / pid
                same_uid = proc.stat().st_uid == os.getuid()
                cwd = (proc / "cwd").resolve(strict=True)
                args = [v.decode() for v in (proc / "cmdline").read_bytes().split(b"\0") if v]
                scripts = [(Path(a) if Path(a).is_absolute() else cwd / a).resolve()
                           for a in args if a.endswith(".py")]
            except (OSError, UnicodeError, RuntimeError) as exc:
                error = type(exc).__name__ + ":" + str(getattr(exc, "errno", None))
        checks = {}
        for version, sha in pins.items():
            expected = root / sha / suffix
            checks[version] = {
                "configured": expected in configured,
                "running": bool(same_uid and not error and expected.resolve() in scripts),
            }
        print(json.dumps({
            "unit": unit, "systemctl_exit": result.returncode,
            "load": props.get("LoadState"), "active": props.get("ActiveState"),
            "pid": pid, "same_uid": same_uid, "process_error": error,
            "configured_scripts": [label(p) for p in configured],
            "running_scripts": [label(p) for p in scripts], "checks": checks,
        }, ensure_ascii=False))
    except (OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({"unit": unit, "error": type(exc).__name__}))
print("READ_ONLY_PROBE_COMPLETE")
