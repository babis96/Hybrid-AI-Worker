#!/usr/bin/env python3
"""Move a recognized Hybrid Worker to a pinned descendant, preserving its state."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

BASE = "18ba190ec3ec495aab3fe86f08ca1a0cba01e99f"
FEATURE = "8efa59924494fc3cdb9311d35afa05cb472d7439"
KNOWN = frozenset((
    "eaa551d337aed1585393b3183cf56f6c1278f7ab",
    "0ec4da8c45321729794bc6401e3651d6741fd1c2",
    "22a1323fc6d86a970643f0ed8f7d5167b183d192",
    "b290da8e1a0ee88549b7acc07219291dd175d091",
    "cbdfadc1b0560341ecaec5c68c7432a1874decd5",
    "b16f9eb965bf8d9b79413ac78eb0b3f1bc9bb639",
    FEATURE,
))
REMOTE = "https://github.com/babis96/Hybrid-AI-Worker.git"
UNIT = "hybrid-worker.service"
REF = "refs/heads/implementation/hw-self-development"
SHA = re.compile(r"[a-f0-9]{40}")


def command(args, cwd=None, timeout=90, env=None):
    p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError("Command failed: " + args[0])
    return p.stdout


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    return command(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                    "-c", "credential.helper=", "-c", "http.followRedirects=false", *args],
                   cwd=root, env=env, timeout=180)


def private_bytes(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
            raise ValueError("Unsafe private file")
        raw = f.read(65537)
        if len(raw) > 65536:
            raise ValueError("Private file too large")
        return raw


def properties():
    raw = command(["systemctl", "--user", "show", UNIT,
                   "--property=LoadState,ActiveState,MainPID,ExecStart"])
    return dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)


def process_script(props):
    pid = props.get("MainPID", "")
    if not pid.isdigit() or int(pid) < 1:
        raise ValueError("No active worker PID")
    proc = Path("/proc") / pid
    if proc.stat().st_uid != os.getuid():
        raise ValueError("Worker belongs to another user")
    cwd = (proc / "cwd").resolve(strict=True)
    args = [v.decode() for v in (proc / "cmdline").read_bytes().split(b"\0") if v]
    scripts = [(Path(a) if Path(a).is_absolute() else cwd / a).resolve()
               for a in args if a.endswith("orchestrator_service.py")]
    if len(scripts) != 1 or str(scripts[0]) not in props.get("ExecStart", ""):
        raise ValueError("Unit and process do not match")
    return scripts[0]


def identify(home, props, target):
    if props.get("ActiveState") != "active":
        raise ValueError("Worker is not active")
    script = process_script(props)
    root = home / ".local/share/hybrid-worker"
    known = {root / "self-development" / BASE / "orchestrator_service.py"}
    known.update(root / "runtime-upgrade" / x / "orchestrator_service.py" for x in KNOWN | {target})
    if script not in known:
        raise ValueError("Unrecognized worker runtime")
    if git(script.parent, "rev-parse", "HEAD").strip() != script.parent.name:
        raise ValueError("Worker checkout is not pinned")
    match = re.search(r"path=(/[^ ;}]+)", props.get("ExecStart", ""))
    if not match or not re.fullmatch(r"/[A-Za-z0-9_./+-]*python[0-9.]*", match.group(1)):
        raise ValueError("Cannot identify worker interpreter")
    return script, match.group(1)


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=20)


def queue_state(db, root):
    with closing(readonly(db)) as c:
        if c.execute("SELECT COUNT(*) FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')").fetchone()[0]:
            raise ValueError("Queue contains running or interrupted work")
        rows = c.execute("SELECT id,state,result FROM backlog WHERE id LIKE 'HW-SD-%'").fetchall()
    current = None
    try:
        current = git(root, "rev-parse", "--verify", REF).strip()
    except RuntimeError:
        if any(state == "PASS" for _, state, _ in rows):
            raise ValueError("Missing local feature ref")
    if current is not None:
        if not SHA.fullmatch(current):
            raise ValueError("Invalid feature ref")
        git(root, "merge-base", "--is-ancestor", BASE, current)
    commits = []
    for _, state, raw in rows:
        if state != "PASS":
            continue
        result = json.loads(raw or "{}")
        commit = result.get("commit", "")
        if (result.get("status") != "PASS" or not isinstance(commit, str)
                or not SHA.fullmatch(commit) or current is None):
            raise ValueError("Invalid self-development receipt")
        git(root, "merge-base", "--is-ancestor", commit, current)
        commits.append(commit)
    if current and current not in (commits or [BASE]):
        raise ValueError("Local feature ref needs reconciliation")
    return current


def fingerprint(path, tables):
    h = hashlib.sha256()
    if not path.exists():
        return h.hexdigest()
    with closing(readonly(path)) as c:
        c.execute("BEGIN")
        exists = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in sorted(set(tables) & exists):
            h.update(table.encode())
            for row in sorted(c.execute("SELECT * FROM " + table), key=repr):
                h.update(repr(row).encode())
    return h.hexdigest()


QUEUE_TABLES = ("backlog", "self_backoff", "self_repair_history", "stages")
QUOTA_TABLES = ("ai22", "api_rate", "budget", "reservations", "account_groups",
                "cooldowns", "model_health", "model_events", "free_reservations", "upstream_config")


def snapshot(p, root):
    head = queue_state(p / "service-backlog.db", root)
    return (head, fingerprint(p / "service-backlog.db", QUEUE_TABLES),
            fingerprint(p / "ledger.db", QUOTA_TABLES),
            fingerprint(p / "multi-model-quota.db", QUOTA_TABLES),
            fingerprint(p / "provider-quota.db", QUOTA_TABLES))


def backup(db):
    if not db.exists():
        return None
    dest = db.with_name(db.stem + ".before-direct-" + str(time.time_ns()) + ".db")
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with closing(readonly(db)) as src, closing(sqlite3.connect(dest)) as dst:
        src.backup(dst)
    return dest


def checkout(runtime, sha):
    runtime.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if runtime.is_symlink():
        raise ValueError("Unsafe runtime directory")
    if not runtime.exists():
        with tempfile.TemporaryDirectory(dir=runtime.parent) as tmp:
            dest = Path(tmp) / "checkout"
            git(None, "clone", "--no-checkout", "--no-tags", REMOTE, str(dest))
            git(dest, "fetch", "--no-tags", "origin", sha)
            git(dest, "checkout", "--detach", sha)
            os.rename(dest, runtime)
    if (git(runtime, "rev-parse", "HEAD").strip() != sha or
            git(runtime, "status", "--porcelain").strip()):
        raise ValueError("Target checkout is not clean and pinned")
    git(runtime, "merge-base", "--is-ancestor", FEATURE, sha)


def unit_override(home, runtime, python):
    paths = command(["systemd-analyze", "--user", "unit-paths"]).splitlines()
    choices = [Path(x) for x in paths if x.endswith("/systemd/user") and Path(x).is_relative_to(home)]
    if not choices:
        raise ValueError("No persistent user unit directory")
    folder = choices[0] / (UNIT + ".d")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "zzzzzzzzz-hybrid-provider-isolation.conf"
    text = ("[Service]\nWorkingDirectory=" + str(runtime) + "\nExecStart=\nExecStart=" +
            python + " " + str(runtime / "orchestrator_service.py") + "\n")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    return path, text


def verify_design(runtime, python, root, config_path):
    """Check the installed catalog against the new design gate before stopping."""
    script = (
        "import json,sys; from pathlib import Path; "
        "from self_development import git,CATALOG_REF,validate_catalog_ref,reviewed_specs,oid; "
        "root=Path(sys.argv[1]); cfg=json.loads(Path(sys.argv[2]).read_text()); "
        "base=oid(cfg['self_development_base']); "
        "ref=git(root,'rev-parse','--verify',CATALOG_REF,check=False); "
        "catalog=oid(ref.stdout.decode().strip()) if ref.returncode==0 else base; "
        "validate_catalog_ref(root,base,catalog); reviewed_specs(root,catalog,cfg)"
    )
    command([python, "-B", "-c", script, str(root), str(config_path)], cwd=runtime, timeout=180)


def install(sha):
    if not isinstance(sha, str) or not SHA.fullmatch(sha) or sha in (BASE, FEATURE):
        raise ValueError("Full target commit required")
    home = Path.home().resolve()
    p = home / ".config/hybrid-worker"
    cfg = json.loads(private_bytes(p / "service-config.json"))
    root = home / ".local/share/hybrid-worker/self-development" / BASE
    runtime = home / ".local/share/hybrid-worker/runtime-upgrade" / sha
    if (cfg.get("self_development_base") != BASE or
            Path(cfg.get("self_development_root", "")).resolve() != root or
            any(cfg.get(k) is not True for k in ("free_only", "billing_disabled_confirmed",
                                                  "self_development_enabled"))):
        raise ValueError("Unexpected worker configuration")
    if any(not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(x)) for x in (home, root, runtime)):
        raise ValueError("Unsupported service path")
    old, python = identify(home, properties(), sha)
    if old == runtime / "orchestrator_service.py":
        print("Target runtime already active.")
        return runtime
    if git(root, "rev-parse", "HEAD").strip() != BASE:
        raise ValueError("Self-development checkout is not pinned")
    queue_state(p / "service-backlog.db", root)
    command(["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
             "--ro-bind", "/usr", "/usr", "--ro-bind-try", "/lib", "/lib",
             "--ro-bind-try", "/lib64", "/lib64", "--dev", "/dev", "--proc", "/proc", "/usr/bin/true"])
    checkout(runtime, sha)
    verify_design(runtime, python, root, p / "service-config.json")
    command([python, "-B", "-m", "unittest", "test_upgrade_provider_isolation", "test_provider_error_policy",
             "test_diagnose_api_admission",
             "test_upgrade_direct", "test_quota_reconciliation", "test_scheduled_batch",
             "test_cp_tap_gate", "test_cp_runner", "test_self_development", "test_self_queue",
             "test_multi_models", "test_provider_dispatch", "test_upgrade_scheduled_batch",
             "test_upgrade_multi_models", "test_upgrade_expansion", "test_upgrade_wal_repair",
             "test_upgrade_wal_repair2", "test_expansion", "test_shared_budget", "test_mixed_quota",
             "test_bulk_enroll_free", "test_model_routing", "test_multi_routing_integration",
             "test_self_candidate_routing", "test_quota_history_integrity", "test_self_catalog_lineage",
             "test_self_design", "test_self_design_integration", "test_self_verifier_evidence",
             "test_kilo_free_routing", "test_orchestrator_recovery_only"],
            cwd=runtime, timeout=300)
    command(["node", "--test", "browser_bridge/auto_core.test.cjs", "browser_bridge/clipboard.test.cjs",
             "browser_bridge/cp003.test.cjs", "browser_bridge/lifecycle.test.cjs",
             "browser_bridge/observer.test.cjs", "browser_bridge/receipts.test.cjs",
             "browser_bridge/test_watch_core.cjs", "browser_bridge/test_worker.cjs"],
            cwd=runtime, timeout=180)
    if git(runtime, "status", "--porcelain").strip():
        raise ValueError("Tests changed the target checkout")
    print("Offline regression tests passed.")
    if identify(home, properties(), sha)[0] != old:
        raise ValueError("Worker changed during preflight")
    override, unit_text = unit_override(home, runtime, python)
    stopped = started = False
    before = None
    try:
        command(["systemctl", "--user", "daemon-reload"])
        if str(runtime / "orchestrator_service.py") not in properties().get("ExecStart", ""):
            raise ValueError("New unit override was not applied")
        queue_state(p / "service-backlog.db", root)
        stopped = True
        command(["systemctl", "--user", "stop", UNIT], timeout=180)
        queue_state(p / "service-backlog.db", root)
        backup(p / "service-backlog.db")
        backup(p / "ledger.db")
        # Import historical provider reservations before the new worker can make requests.
        try:
            command([python, "-B", "-c", "from pathlib import Path; from quota_reconciliation import prepare; "
                     "from oauth_transport import private_read; import json,sys; p=Path(sys.argv[1]); "
                     "prepare(p,json.loads(private_read(p/'service-config.json')))", str(p)], cwd=runtime, timeout=180)
        except RuntimeError:
            raise ValueError("Quota reconciliation failed. Existing records preserved; inspect local configuration") from None
        before = snapshot(p, root)
        started = True
        command(["systemctl", "--user", "start", UNIT], timeout=120)
        for _ in range(3):
            time.sleep(2)
            actual, _ = identify(home, properties(), sha)
            if actual != runtime / "orchestrator_service.py":
                raise RuntimeError("New worker did not stay active")
        print("Pinned runtime active. Local feature ref and quota history preserved.")
        return runtime
    except Exception:
        if started:
            command(["systemctl", "--user", "stop", UNIT], timeout=180)
            if before is None or snapshot(p, root) != before:
                raise RuntimeError("New state exists. Service stopped for manual reconciliation") from None
        if override.exists() and override.read_text() == unit_text:
            override.unlink()
        command(["systemctl", "--user", "daemon-reload"])
        if stopped:
            queue_state(p / "service-backlog.db", root)
            command(["systemctl", "--user", "start", UNIT], timeout=120)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("commit")
    args = parser.parse_args()
    try:
        result = install(args.commit)
        print("Extension directory:", result / "browser_bridge")
    except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as e:
        print("Upgrade stopped:", type(e).__name__, str(e) if isinstance(e, ValueError) else
              ("New state exists. Service stopped for manual reconciliation" if
               str(e) == "New state exists. Service stopped for manual reconciliation" else ""), file=sys.stderr)
        sys.exit(1)
