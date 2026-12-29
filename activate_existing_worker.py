#!/usr/bin/env python3
"""Verify and start an already configured local Hybrid Worker systemd service."""
import ast
import json
import os
import pwd
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

UNIT = "hybrid-worker.service"

def run(args, timeout=30):
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout)

def properties(scope):
    p = run(["systemctl", *scope, "show", UNIT,
             "--property=LoadState,ActiveState,WorkingDirectory,ExecStart,User,MainPID"])
    return dict(line.split("=", 1) for line in p.stdout.splitlines() if "=" in line)

def private_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "r") as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise ValueError("unsafe private file")
        data = f.read(65537)
        if len(data) > 65536:
            raise ValueError("private file too large")
        return data

def check_helpers(source):
    tree = ast.parse(source)
    names = {"private_dir", "private_read", "private_write"}
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if len(tree.body) != 3:
        raise ValueError("missing private storage helpers")
    ns = {"os": os, "stat": stat, "Path": Path}
    exec(compile(tree, "oauth_transport.py", "exec"), ns)
    old = os.environ.get("HOME")
    with tempfile.TemporaryDirectory() as d:
        try:
            os.environ["HOME"] = d
            p = ns["private_dir"]()
            ns["private_write"](p / "fixture", "synthetic")
            if ns["private_read"](p / "fixture") != "synthetic":
                raise ValueError("private storage roundtrip failed")
            (p / "fixture").chmod(0o644)
            try:
                ns["private_read"](p / "fixture")
            except ValueError:
                pass
            else:
                raise ValueError("insecure file accepted")
        finally:
            if old is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = old

def repair(root):
    path = root / "oauth_transport.py"
    if path.is_symlink() or not path.is_file() or path.stat().st_uid != os.getuid():
        raise ValueError("unsafe source file")
    original = path.read_text()
    fixed = original.replace("getattr(os,getuid,lambda:None)", 'getattr(os,"getuid",lambda:None)')
    fixed = fixed.replace("getattr(os,O_NOFOLLOW,0)", 'getattr(os,"O_NOFOLLOW",0)')
    check_helpers(fixed)
    if fixed == original:
        return False
    branch = run(["git", "-C", str(root), "branch", "--show-current"])
    if branch.returncode or branch.stdout.strip() in ("", "main", "master"):
        raise ValueError("refusing source changes on default or unknown branch")
    backup = path.with_name(path.name + ".before-worker-activation.bak")
    with open(backup, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(original)
        f.flush()
        os.fsync(f.fileno())
    fd, tmp = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(fixed)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print("Private storage repaired; backup:", backup, flush=True)
    return True

def main():
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "getuid"):
        raise ValueError("Linux/POSIX required")
    choices = [(s, properties(s)) for s in (["--user"], [])]
    matches = [(s, p) for s, p in choices if p.get("LoadState") == "loaded"]
    if len(matches) != 1:
        raise ValueError("expected exactly one installed " + UNIT + "; found " + str(len(matches)))
    scope, p = matches[0]
    if not scope and p.get("User", "") != pwd.getpwuid(os.getuid()).pw_name:
        raise ValueError("system service must run as the current user")
    command = p.get("ExecStart", "")
    match = re.search(r"(?:^|[\s=])(/[^ ;]+/orchestrator_service\.py)(?=[ ;]|$)", command)
    if match:
        root = Path(match.group(1)).parent.resolve()
    elif "orchestrator_service.py" in command and p.get("WorkingDirectory"):
        root = Path(p["WorkingDirectory"]).resolve()
    else:
        raise ValueError("service does not identify orchestrator_service.py")
    if not root.is_relative_to(Path.home().resolve()) or not (root / "orchestrator_service.py").is_file():
        raise ValueError("unrecognized service working directory")
    config = Path.home() / ".config" / "hybrid-worker"
    if config.is_symlink() or config.stat().st_uid != os.getuid() or stat.S_IMODE(config.stat().st_mode) != 0o700:
        raise ValueError("unsafe configuration directory")
    cfg = json.loads(private_file(config / "service-config.json"))
    if cfg.get("free_only") is not True or cfg.get("billing_disabled_confirmed") is not True:
        raise ValueError("free-only configuration not confirmed")
    if not private_file(config / "gemini.key").strip():
        raise ValueError("Gemini key missing")
    changed = repair(root)
    action = "restart" if changed and p.get("ActiveState") == "active" else "start"
    result = run(["systemctl", *scope, action, UNIT], timeout=120)
    if result.returncode:
        raise ValueError("systemctl " + action + " failed; inspect unit permissions and journal locally")
    after = properties(scope)
    print("Service:", UNIT, "scope:", "user" if scope else "system",
          "state:", after.get("ActiveState", "unknown"), "pid:", after.get("MainPID", "unknown"))
    print("Free-only configuration confirmed locally; actual Google billing and task completion require separate evidence.")
    if after.get("ActiveState") != "active" or not str(after.get("MainPID", "")).isdigit() or int(after["MainPID"]) <= 0:
        raise ValueError("service is not active")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError) as e:
        print("Activation stopped:", str(e), file=sys.stderr)
        sys.exit(1)
