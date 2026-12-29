#!/usr/bin/env python3
"""Run bounded provider canaries with the existing worker's quota accounting.

Dry-run by default. Only minute limits are waited out. No request is retried
after a result other than the existing tool's pre-dispatch quota rejection.
"""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing

SUPPORTED_RUNTIME = "03e2c0055b764f2dd6cb4ba20460e91a4bf8bd25"
MINUTE_REASONS = frozenset(("provider_requests_minute", "provider_tokens_minute",
                            "shared_requests_minute", "shared_tokens_minute"))
GROUP_REASONS = frozenset(("provider_requests_minute", "provider_requests_day",
                           "provider_tokens_minute", "provider_tokens_day", "provider_units_day"))
QUOTA_SKIP = "SKIP quota/cooldown"


def verify_runtime(root, expected=SUPPORTED_RUNTIME):
    """The skip-before-dispatch contract below belongs to this pinned runtime."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_NO_REPLACE_OBJECTS="1", GIT_TERMINAL_PROMPT="0")
    def git(*args):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                               "-C", str(root), *args], env=env, capture_output=True,
                              text=True, timeout=30, check=True).stdout.strip()
    if git("rev-parse", "--verify", "HEAD") != expected or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("runtime is not the supported clean commit")


def admission_reasons(model, snapshot, now, payload_size, diagnostic_reasons):
    """Mirror the reservation's account-group checks across all providers."""
    result = [r for r in diagnostic_reasons(model, snapshot, now, payload_size) if r not in GROUP_REASONS]
    limits = model["limits"]
    tokens = 2 * payload_size + model["max_output_tokens"] + 2048
    day = [r for r in snapshot["rows"] if r[1] == model["group"] and r[2] > now - 86400]
    minute = [r for r in day if r[2] > now - 60]
    if len(minute) + 1 > limits["requests_minute"]:
        result.append("provider_requests_minute")
    if len(day) + 1 > limits["requests_day"]:
        result.append("provider_requests_day")
    if tokens > limits["tokens_minute"]:
        result.append("request_exceeds_provider_tokens_minute")
    elif sum(r[3] for r in minute) + tokens > limits["tokens_minute"]:
        result.append("provider_tokens_minute")
    if tokens > limits["tokens_day"]:
        result.append("request_exceeds_provider_tokens_day")
    elif sum(r[3] for r in day) + tokens > limits["tokens_day"]:
        result.append("provider_tokens_day")
    if model["units_per_call"] > limits["units_day"]:
        result.append("request_exceeds_provider_units_day")
    elif sum(r[4] for r in day) + model["units_per_call"] > limits["units_day"]:
        result.append("provider_units_day")
    if tokens > 250000:
        result.append("request_exceeds_shared_tokens")
    return result


def scan(models, inspect, attempt, *, run=False, wait_budget=480, clock=time, emit=None):
    """Wait only for rolling minute limits, with at most one dispatch per model."""
    if type(wait_budget) is not int or not 0 <= wait_budget <= 1800:
        raise ValueError("wait budget must be 0..1800 seconds")
    if len(models) > 20:
        raise ValueError("at most 20 candidates")
    if emit is None:
        emit = lambda *a: print(*a, flush=True)
    remaining = float(wait_budget)
    results = []

    def pause(seconds):
        nonlocal remaining
        duration = min(float(seconds), remaining)
        if duration <= 0:
            return False
        before = clock.monotonic()
        clock.sleep(duration)
        remaining -= max(duration, clock.monotonic() - before)
        return True

    for model in models:
        name = model["provider"], model["model"]
        race_retries = 0
        while True:
            reasons = inspect(model)
            if not reasons and not run:
                status = "LOCAL_READY"
                break
            if reasons:
                if run and set(reasons) <= MINUTE_REASONS and remaining > 0:
                    emit(*name, "WAIT minute limit", round(remaining), "s wait budget left")
                    if pause(61):
                        continue
                status = "SKIP " + ",".join(reasons)
                break
            rows = attempt(model)
            if len(rows) != 1 or tuple(rows[0][:2]) != name or not isinstance(rows[0][2], str):
                raise ValueError("unexpected canary result")
            status = rows[0][2]
            if status == QUOTA_SKIP and race_retries < 2 and remaining > 0:
                # This exact result is returned before invoke() by the pinned runtime.
                race_retries += 1
                if pause(2):
                    continue
            break
        results.append((*name, status))
        emit(*name, status)
    emit("Summary:", dict(Counter(row[2] for row in results)))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--wait-budget", type=int, default=480)
    parser.add_argument("--run", action="store_true", help="send quota-accounted canaries")
    args = parser.parse_args(argv)
    if not 0 <= args.offset <= 300 or not 1 <= args.limit <= 20 or not 0 <= args.wait_budget <= 1800:
        parser.error("offset 0..300, limit 1..20, wait-budget 0..1800")
    try:
        runtime = args.runtime.resolve(strict=True)
        verify_runtime(runtime)
        sys.path.insert(0, str(runtime))
        import certify_models
        import diagnose_api_admission as diagnostic
        from multi_models import PROVIDERS, load
        from oauth_transport import private_dir, private_read
        if args.provider not in PROVIDERS:
            parser.error("unknown provider")
        p = private_dir()
        cfg = json.loads(private_read(p / "service-config.json"))
        models = [m for m in load(p, cfg) if m["provider"] == args.provider]
        models = models[args.offset:args.offset + args.limit]
        if not models:
            print("No eligible candidates in this range.")
            return 0
        ledger = p / "ledger.db"
        def inspect(model):
            now = time.time()
            with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True, timeout=20)) as db:
                state = diagnostic.snapshot(db, now)
            return admission_reasons(model, state, now, diagnostic.smoke_payload_size(), diagnostic.reasons)
        def attempt(model):
            return certify_models.certify(p, cfg, [model], 1)
        scan(models, inspect, attempt, run=args.run, wait_budget=args.wait_budget)
        return 0
    except KeyboardInterrupt:
        print("Stopped. A dispatched request may have used quota.", file=sys.stderr)
        return 130
    except (OSError, ValueError, TypeError, KeyError, ImportError, sqlite3.Error,
            subprocess.SubprocessError) as error:
        print("Canary scan stopped:", type(error).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
