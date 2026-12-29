#!/usr/bin/env python3
"""A finite, quota-accounted Cloudflare canary campaign for the pinned runtime."""
import argparse
from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import time
import urllib.error

RUNTIME_SHA = "03e2c0055b764f2dd6cb4ba20460e91a4bf8bd25"
CAMPAIGN = "cf-remaining-v1"
TARGETS = (
    "@cf/openai/gpt-oss-20b",
    "@cf/qwen/qwen2.5-coder-32b-instruct",
    "@cf/qwen/qwen3.8-27b",
    "@cf/zai-org/glm-4.7-flash",
)
UNIT = "hybrid-worker-cf-canary-v1"
LIFETIME = 72 * 3600
MAX_DISPATCHES_PER_TICK = 2


def git_check(runtime):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    def git(*args):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                               "-C", str(runtime), *args], env=env, capture_output=True,
                              text=True, timeout=30, check=True).stdout.strip()
    if git("rev-parse", "--verify", "HEAD") != RUNTIME_SHA or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("runtime not pinned and clean")


def read_private(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("unsafe file")
        data = f.read(1048577)
        if len(data) > 1048576:
            raise ValueError("file too large")
        return data


def write_once(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if read_private(path) != data:
            raise ValueError("existing file differs") from None
        return False
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return True


@contextmanager
def campaign_lock(p):
    fd = os.open(p / (CAMPAIGN + ".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("unsafe lock")
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def ticket_for(model):
    digest = hashlib.sha256((model["provider"] + "::" + model["model"]).encode()).hexdigest()
    return "canary:" + CAMPAIGN + ":" + digest


def receipt(db, model):
    """A reservation without a receipt is uncertain and must never be resent."""
    ticket = ticket_for(model)
    reserved = db.execute("SELECT provider,model FROM reservations WHERE identity=?", (ticket,)).fetchone()
    event = db.execute("SELECT provider,model,status FROM model_events WHERE ticket=?",
                       (hashlib.sha256(ticket.encode()).hexdigest(),)).fetchone()
    expected = (model["provider"], model["model"])
    if (reserved and reserved != expected) or (event and event[:2] != expected):
        raise ValueError("conflicting receipt")
    if event:
        allowed = {"pass", "invalid", "invalid_json", "invalid_schema", "invalid_python", "invalid_value",
                   "http_auth", "http_rate", "http_error", "network", "error"}
        if event[2] not in allowed and not re.fullmatch(r"http_(?:model_)?[45][0-9]{2}", event[2]):
            raise ValueError("invalid receipt status")
        return event[2].upper()
    return "UNCERTAIN" if reserved else None


def receipts(p):
    with closing(sqlite3.connect((p / "ledger.db").resolve().as_uri() + "?mode=ro", uri=True, timeout=20)) as db:
        return {name: receipt(db, {"provider": "cloudflare", "model": name}) for name in TARGETS}


def publish(p, cfg, connect=None):
    """Append only public-safe campaign receipts to the existing shared log."""
    if cfg.get("self_log_enabled") is not True:
        return True
    results = {name: status for name, status in receipts(p).items() if status}
    if not results:
        return True
    body = json.dumps(results, sort_keys=True, separators=(",", ":"))
    marker = "HW_CF_CANARY:" + CAMPAIGN + ":" + hashlib.sha256(body.encode()).hexdigest()[:16]
    try:
        if connect is None:
            from scheduled_doc import connect
        connect(p).ensure_line("log", marker, marker + " " + body)
        return True
    except Exception:
        print("Shared log unavailable. Publication will be retried.", flush=True)
        return False


def payload():
    source = "VALUE = 1\n"
    return json.dumps(dict(objective="Change VALUE to 2.", files=[
        dict(path="sample.py", before_sha256=hashlib.sha256(source.encode()).hexdigest(), source=source)]))


def dispatch(p, model, budget, invoke, classify, handle_http, read_key):
    """Match the pinned certifier, using a stable reservation identity."""
    body = payload()
    if len(body.encode()) > model["max_input_bytes"]:
        return "DEFERRED input limit", False
    key = read_key(p / "cloudflare.key").strip()
    if not key:
        return "DEFERRED credentials", False
    ticket = ticket_for(model)
    bound = 2 * len(body.encode()) + model["max_output_tokens"] + 2048
    if bound > 250000 or not budget.reserve(model, ticket, bound, shared=True):
        return "DEFERRED quota/cooldown", False
    started = time.monotonic()
    status = "error"
    handled = False
    try:
        status = classify(invoke(model, key, body), body)
    except urllib.error.HTTPError as error:
        status = handle_http(budget, model, error)
        handled = True
    except (urllib.error.URLError, TimeoutError, OSError):
        status = "network"
    except Exception:
        status = "error"
    if not handled:
        budget.outcome(model, status == "pass", 0 if status == "pass" else 60)
    budget.record(model, ticket, status, (time.monotonic() - started) * 1000)
    return status.upper(), True


def run_campaign(p, models, budget, dispatch_one, read_receipts):
    """Only unattempted targets may dispatch. The ledger is the receipt store."""
    prior = read_receipts(p)
    available = {m["model"]: m for m in models if m["provider"] == "cloudflare" and m["model"] in TARGETS}
    sent = 0
    results = {}
    for name in TARGETS:
        if prior[name]:
            results[name] = prior[name]
        elif name not in available:
            results[name] = "DEFERRED not eligible"
        elif sent >= MAX_DISPATCHES_PER_TICK:
            results[name] = "DEFERRED tick limit"
        else:
            status, dispatched = dispatch_one(p, available[name], budget)
            results[name] = status
            sent += int(dispatched)
        print("cloudflare", name, results[name], flush=True)
    final = read_receipts(p)
    return results, all(final.values())


def systemctl(*args, check=True):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True,
                          timeout=40, check=check).stdout.strip()


def disable_timer():
    systemctl("disable", "--now", UNIT + ".timer")
    print("Timer disabled.", flush=True)


def manifest(p, runtime, script_hash, create=False):
    path = p / (CAMPAIGN + ".json")
    if create and not path.exists():
        now = int(time.time())
        record = {"campaign": CAMPAIGN, "runtime": str(runtime), "runtime_sha": RUNTIME_SHA,
                  "script_sha256": script_hash, "created": now, "expires": now + LIFETIME}
        write_once(path, (json.dumps(record, sort_keys=True) + "\n").encode())
    data = json.loads(read_private(path))
    if (set(data) != {"campaign", "runtime", "runtime_sha", "script_sha256", "created", "expires"}
            or data["campaign"] != CAMPAIGN or data["runtime"] != str(runtime)
            or data["runtime_sha"] != RUNTIME_SHA or data["script_sha256"] != script_hash
            or type(data["created"]) is not int or type(data["expires"]) is not int
            or data["expires"] - data["created"] != LIFETIME):
        raise ValueError("campaign manifest mismatch")
    return data


def expired(data, now=None):
    now = int(time.time()) if now is None else now
    return now < data["created"] - 300 or now >= data["expires"]


def existing_config_dir():
    p = Path.home().resolve() / ".config/hybrid-worker"
    info = p.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("unsafe config directory")
    return p


def safe_path(path):
    if not re.fullmatch(r"/[A-Za-z0-9_./+-]+", str(path)):
        raise ValueError("unsupported path")
    return str(path)


def unit_folder(home):
    out = subprocess.run(["systemd-analyze", "--user", "unit-paths"], capture_output=True, text=True,
                         timeout=30, check=True).stdout.splitlines()
    choices = [Path(s) for s in out if s.endswith("/systemd/user") and Path(s).is_relative_to(home)]
    if not choices:
        raise ValueError("no persistent user unit path")
    return choices[0]


def worker_python():
    """Reuse the worker's interpreter, including its virtual environment."""
    spec = systemctl("show", "hybrid-worker.service", "--property=ExecStart", "--value")
    paths = re.findall(r"path=(/[A-Za-z0-9_./+-]*python[0-9.]*)[ ;}]", spec)
    if len(paths) != 1 or not os.access(paths[0], os.X_OK):
        raise ValueError("cannot identify worker interpreter")
    return paths[0]


def install(p, runtime, source):
    home = Path.home().resolve()
    folder = home / ".local/share/hybrid-worker/canary-campaign-v1"
    runner = folder / "runner.py"
    python = worker_python()
    for path in (home, runtime, runner, python):
        safe_path(path)
    source_hash = hashlib.sha256(source).hexdigest()
    units = unit_folder(home)
    service = ("[Unit]\nDescription=Hybrid Worker bounded Cloudflare canaries\n"
               "[Service]\nType=oneshot\nUMask=0077\nTimeoutStartSec=600\n"
               "ExecStart=" + python + " -B " + str(runner) +
               " --tick --runtime " + str(runtime) + "\n")
    timer = ("[Unit]\nDescription=Check pending Hybrid Worker Cloudflare canaries\n"
             "[Timer]\nOnCalendar=hourly\nPersistent=true\nRandomizedDelaySec=60\n"
             "Unit=" + UNIT + ".service\n[Install]\nWantedBy=timers.target\n")
    # Check all existing files before creating any new ones.
    for path, data in ((runner, source), (units / (UNIT + ".service"), service.encode()),
                       (units / (UNIT + ".timer"), timer.encode())):
        if path.exists() and read_private(path) != data:
            raise ValueError("existing installation differs")
    data = manifest(p, runtime, source_hash, create=True)
    if expired(data):
        raise ValueError("campaign expired or clock invalid")
    if (p / "ledger.db").exists() and all(receipts(p).values()):
        raise ValueError("campaign already complete")
    write_once(runner, source)
    write_once(units / (UNIT + ".service"), service.encode())
    write_once(units / (UNIT + ".timer"), timer.encode())
    systemctl("daemon-reload")
    systemctl("enable", "--now", UNIT + ".timer")
    systemctl("is-active", UNIT + ".timer")
    systemctl("start", "--no-block", UNIT + ".service")
    print("Timer active. First check queued. The campaign stops after completion or 72 hours.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--install", action="store_true")
    mode.add_argument("--tick", action="store_true")
    mode.add_argument("--status", action="store_true")
    parser.add_argument("--runtime", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        runtime = args.runtime.resolve()
        source = Path(__file__).read_bytes()
        script_hash = hashlib.sha256(source).hexdigest()
        # Expiration must work even if the pinned runtime was removed or changed.
        if args.tick:
            p = existing_config_dir()
            data = manifest(p, runtime, script_hash)
            if expired(data):
                print("Campaign expired or clock invalid.", flush=True)
                disable_timer()
                return 0
        runtime = runtime.resolve(strict=True)
        git_check(runtime)
        sys.path.insert(0, str(runtime))
        import certify_models
        import multi_models
        from oauth_transport import private_dir, private_read
        from unified_budget import open_budget
        from quota_reconciliation import reconcile
        p = private_dir()
        if args.install:
            cfg = json.loads(private_read(p / "service-config.json"))
            models = multi_models.load(p, cfg)
            if not set(TARGETS) <= {m["model"] for m in models if m["provider"] == "cloudflare"}:
                raise ValueError("targets not eligible under free-only configuration")
            install(p, runtime, source)
            return 0
        data = manifest(p, runtime, script_hash)
        if args.status:
            for name, status in receipts(p).items():
                print("cloudflare", name, status or "PENDING")
            print("Expires UTC epoch:", data["expires"])
            return 0
        with campaign_lock(p):
            if expired(data):
                print("Campaign expired or clock invalid.", flush=True)
                disable_timer()
                return 0
            cfg = json.loads(private_read(p / "service-config.json"))
            if all(receipts(p).values()):
                print("Campaign already complete.", flush=True)
                if publish(p, cfg):
                    disable_timer()
                return 0
            models = multi_models.load(p, cfg)
            if not (p / "ledger.db").is_file():
                raise ValueError("existing ledger required")
            budget = open_budget(p)
            reconcile(p, models)
            def dispatch_one(path, model, b):
                return dispatch(path, model, b, multi_models.invoke, certify_models.classify_smoke,
                                multi_models.handle_http_failure, private_read)
            _, done = run_campaign(p, models, budget, dispatch_one, receipts)
            published = publish(p, cfg)
            if done and published:
                disable_timer()
            return 0
    except BlockingIOError:
        print("Campaign already running.", flush=True)
        return 0
    except (OSError, ValueError, TypeError, KeyError, ImportError, sqlite3.Error,
            subprocess.SubprocessError) as error:
        print("Campaign stopped:", type(error).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
