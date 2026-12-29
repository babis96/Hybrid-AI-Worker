#!/usr/bin/env python3
"""Inspect local Hybrid Worker admission limits without sending API requests."""
import argparse
import hashlib
import json
import math
import re
import sqlite3
import sys
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

EVENT_STATUSES = frozenset(("pass", "invalid", "http_auth", "http_rate", "http_error",
                            "invalid_json", "invalid_schema", "invalid_python", "invalid_value",
                            "network", "error"))


def recent_events(db):
    """Return bounded, non-secret event metadata, never reservation identities."""
    events = []
    for provider in ("openrouter", "cloudflare"):
        for model, status, elapsed, ts in db.execute(
                "SELECT model,status,elapsed_ms,ts FROM model_events WHERE provider=? "
                "ORDER BY ts DESC LIMIT 5", (provider,)):
            model = model if isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9_@./:-]{1,180}", model) else "unknown"
            status = status if (status in EVENT_STATUSES or isinstance(status, str)
                                and re.fullmatch(r"http_(?:model_)?[45][0-9]{2}", status)) else "unknown"
            events.append((provider, model, status, elapsed, ts))
    return events


def print_events(events):
    print("Recent OpenRouter / Cloudflare events (up to 5 per provider):")
    if not events:
        print("No recorded events.")
    for provider, model, status, elapsed, ts in events:
        stamp = datetime.fromtimestamp(ts, timezone.utc).isoformat()
        print(provider, model, status, stamp, str(elapsed) + "ms")
    print("Event categories may be coarse. http_auth includes 401/402/403.")


def smoke_payload_size():
    source = "VALUE = 1\n"
    payload = json.dumps(dict(objective="Change VALUE to 2.", files=[
        dict(path="sample.py", before_sha256=hashlib.sha256(source.encode()).hexdigest(),
             source=source)]))
    return len(payload.encode())


def snapshot(db, now):
    """Read one consistent snapshot. Never migrate, reserve or change the ledger."""
    db.execute("BEGIN")
    try:
        if not db.execute("SELECT 1 FROM worker_migrations WHERE name='provider-ledger-v1'").fetchone():
            raise ValueError("provider ledger migration not confirmed")
        day = datetime.fromtimestamp(now, timezone.utc).date().isoformat()
        row = db.execute("SELECT used FROM budget WHERE day=?", (day,)).fetchone()
        used = row[0] if row else 0
        count = db.execute("SELECT COUNT(*) FROM ai22 WHERE day=?", (day,)).fetchone()[0]
        rate = db.execute("SELECT COUNT(*),COALESCE(SUM(tokens),0) FROM api_rate WHERE ts>?",
                          (now - 60,)).fetchone()
        groups = dict(db.execute("SELECT provider,account_group FROM account_groups"))
        cool = dict(db.execute("SELECT provider,until FROM cooldowns WHERE until>?", (now,)))
        health = {(p, m): until for p, m, until in db.execute(
            "SELECT provider,model,until FROM model_health WHERE until>?", (now,))}
        rows = list(db.execute("SELECT provider,account_group,created,tokens,units "
                               "FROM reservations WHERE created>?", (now - 86400,)))
        return dict(used=used, count=count, rate=rate, groups=groups, cool=cool,
                    health=health, rows=rows, events=recent_events(db))
    finally:
        db.rollback()


def reasons(m, s, now, payload_size):
    """Mirror the local checks for one certify_models.py smoke reservation."""
    p, model, group, lim = m["provider"], m["model"], m["group"], m["limits"]
    tokens = 2 * payload_size + m["max_output_tokens"] + 2048
    result = []
    if payload_size > m["max_input_bytes"]:
        result.append("input_limit")
    if s["groups"].get(p, group) != group:
        result.append("account_group_mismatch")
    if s["cool"].get(p, 0) > now:
        result.append("provider_cooldown_" + str(math.ceil(s["cool"][p] - now)) + "s")
    until = s["health"].get((p, model), 0)
    if until > now:
        result.append("model_cooldown_" + str(math.ceil(until - now)) + "s")
    day = [r for r in s["rows"] if r[0] == p and r[1] == group]
    minute = [r for r in day if r[2] > now - 60]
    if len(minute) + 1 > lim["requests_minute"]:
        result.append("provider_requests_minute")
    if len(day) + 1 > lim["requests_day"]:
        result.append("provider_requests_day")
    if sum(r[3] for r in minute) + tokens > lim["tokens_minute"]:
        result.append("provider_tokens_minute")
    if sum(r[3] for r in day) + tokens > lim["tokens_day"]:
        result.append("provider_tokens_day")
    if sum(r[4] for r in day) + m["units_per_call"] > lim["units_day"]:
        result.append("provider_units_day")
    if s["used"] < 0 or s["used"] + s["count"] >= 450:
        result.append("shared_requests_day")
    if s["rate"][0] >= 15:
        result.append("shared_requests_minute")
    if s["rate"][1] + tokens > 250000:
        result.append("shared_tokens_minute")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--events-only", action="store_true", help="show recorded events without loading credentials")
    args = parser.parse_args()
    if not args.events_only and args.runtime is None:
        parser.error("--runtime is required unless --events-only is set")
    p = Path.home() / ".config/hybrid-worker"
    try:
        if not args.events_only:
            sys.path.insert(0, str(args.runtime.resolve(strict=True)))
            from multi_models import load
            from oauth_transport import private_read
            cfg = json.loads(private_read(p / "service-config.json"))
            models = load(p, cfg)
            print("Eligible models:", len(models))
        ledger = p / "ledger.db"
        if not ledger.is_file():
            print("Ledger unavailable; no admission verdict.")
            return 1
        now = time.time()
        with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True, timeout=20)) as db:
            s = snapshot(db, now)
        if args.events_only:
            print_events(s["events"])
            print("Snapshot only. No inference sent.")
            return 0
        print("Shared daily reservations:", s["used"] + s["count"], "/ 450")
        print("Shared last minute:", s["rate"][0], "requests,", s["rate"][1], "tokens")
        for m in models:
            why = reasons(m, s, now, smoke_payload_size())
            print(m["provider"], m["model"], "BLOCKED " + ",".join(why) if why else "LOCAL_READY")
        print_events(s["events"])
        print("Snapshot only. No inference sent. Admission can change after reconciliation or concurrent work.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, ImportError, sqlite3.Error) as exc:
        print("Diagnostic unavailable:", type(exc).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
