"""Run trusted test suites in an isolated, bounded local sandbox."""
import hashlib
import os
import re
import resource
import shutil
import subprocess
import tempfile
from pathlib import Path
from task_policy import plan, validate_patch, path_ok, evaluate


def summarize(data, exit_code, expected):
    counts = re.findall(rb"^Ran (\d+) tests? in ", data, re.M)
    executed = int(counts[0]) if len(counts) == 1 else 0
    failures = [v.decode("ascii") for v in re.findall(rb"^FAIL: ([A-Za-z0-9_.]+)", data, re.M)]
    errors = [v.decode("ascii") for v in re.findall(rb"^ERROR: ([A-Za-z0-9_.]+)", data, re.M)]
    clean = bool(re.search(rb"^OK\r?$", data, re.M))
    status = evaluate(exit_code, executed, expected)
    if status == "PASS" and (not clean or failures or errors):
        status = "FAIL"
    return {"status": status, "executed": executed, "exit_code": exit_code,
            "failed_tests": failures, "error_tests": errors,
            "output_sha256": hashlib.sha256(data).hexdigest(),
            "evidence_trust": "process-reported"}


def run_suite(inventory, suite, changes=None):
    changes = changes or {}
    if set(changes) - set(inventory):
        raise ValueError("unknown changed file")
    if set(suite) != {"modules", "expected"} or not isinstance(suite["modules"], list) or not suite["modules"]:
        raise ValueError("suite policy")
    if not all(isinstance(m, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", m) for m in suite["modules"]):
        raise ValueError("suite modules")
    if type(suite["expected"]) is not int or suite["expected"] < 1:
        raise ValueError("expected count")
    if len(inventory) > 256 or any(not path_ok(k) or not isinstance(v, bytes) or len(v) > 65536 for k, v in inventory.items()):
        raise ValueError("inventory scope")
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise RuntimeError("sandbox unavailable")
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for k, v in inventory.items():
            f = root / k
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(changes.get(k, v))
        cmd = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
               "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
               "--ro-bind-try", "/lib64", "/lib64", "--ro-bind", d, "/work",
               "--tmpfs", "/tmp", "--dev", "/dev", "--proc", "/proc", "--chdir", "/work",
               "--setenv", "HOME", "/tmp", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
               "/usr/bin/python3", "-m", "unittest", "-v", *suite["modules"]]
        def limits():
            resource.setrlimit(resource.RLIMIT_FSIZE, (262144, 262144))
            resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
            resource.setrlimit(resource.RLIMIT_AS, (536870912, 536870912))
        with tempfile.TemporaryFile() as output:
            r = subprocess.run(cmd, stdout=output, stderr=subprocess.STDOUT, timeout=45,
                               env={"PATH": os.defpath}, preexec_fn=limits)
            output.seek(0)
            data = output.read(262145)
    if len(data) > 262144:
        raise ValueError("output limit")
    if r.returncode != 0 and data.startswith(b"bwrap:"):
        raise RuntimeError("sandbox unavailable")
    return summarize(data, r.returncode, suite["expected"])


def execute(task, inventory, policy, patch, *, approved=False):
    if approved is not True:
        raise ValueError("approval required")
    p = plan(task, inventory, policy)
    changes = validate_patch(p, patch, inventory)
    result = run_suite(inventory, policy["suites"][p["suite"]], changes)
    return dict(result, changed_files=sorted(changes))
