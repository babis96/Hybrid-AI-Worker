#!/usr/bin/env python3
"""List eligible models; --run explicitly spends bounded free requests."""
import argparse
import ast
import hashlib
import json
import time
import urllib.error

from multi_models import PROVIDERS, handle_http_failure, invoke, load, valid_patch
from oauth_transport import private_dir, private_read
from unified_budget import open_budget
from quota_reconciliation import reconcile
from usage_meter import measure


def classify_smoke(raw, payload):
    """Classify a synthetic response without storing or printing its contents."""
    if not isinstance(raw, str) or len(raw.encode()) > 262144:
        return "invalid_schema"
    try:
        json.loads(raw)
    except (ValueError, TypeError):
        return "invalid_json"
    if not valid_patch(raw, payload):
        return "invalid_schema"
    try:
        actual = ast.dump(ast.parse(json.loads(raw)[0]["replacement"]))
    except (SyntaxError, ValueError, TypeError, RecursionError):
        return "invalid_python"
    return "pass" if actual == ast.dump(ast.parse("VALUE = 2")) else "invalid_value"


def certify(p, cfg, models, limit, transport=invoke):
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("limit must be 1..20")
    allowed = load(p, cfg)
    if any(m not in allowed for m in models):
        raise ValueError("model not authorized")
    budget = open_budget(p)
    reconcile(p, allowed)
    source = "VALUE = 1\n"
    payload = json.dumps(dict(objective="Change VALUE to 2.", files=[
        dict(path="sample.py", before_sha256=hashlib.sha256(source.encode()).hexdigest(), source=source)]))
    results = []
    for m in models[:limit]:
        if len(payload.encode()) > m["max_input_bytes"]:
            results.append((m["provider"], m["model"], "SKIP input"))
            continue
        ticket = "certify:" + str(time.time_ns()) + ":" + hashlib.sha256(
            (m["provider"] + ":" + m["model"]).encode()).hexdigest()[:20]
        bound = 2 * len(payload.encode()) + m["max_output_tokens"] + 2048
        if not budget.reserve(m, ticket, bound, shared=True):
            results.append((m["provider"], m["model"], "SKIP quota/cooldown"))
            continue
        started = time.monotonic()
        status = "network"
        handled = False
        try:
            key = "" if m["provider"] == "ollama" else private_read(p / (m["provider"] + ".key")).strip()
            with measure(p / "ledger.db", ticket, m["provider"], m["model"], kind="smoke"):
                raw = transport(m, key, payload)
            status = classify_smoke(raw, payload)
            ok = status == "pass"
        except urllib.error.HTTPError as error:
            status = handle_http_failure(budget, m, error)
            handled = True
            ok = False
        except Exception:
            ok = False
        if not handled:
            budget.outcome(m, ok, 0 if ok else 60)
        budget.record(m, ticket, status, (time.monotonic() - started) * 1000)
        results.append((m["provider"], m["model"], status.upper()))
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=sorted(PROVIDERS))
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--offset", type=int, default=0, help="zero-based start in the filtered list")
    parser.add_argument("--run", action="store_true", help="send up to --limit quota-accounted requests")
    args = parser.parse_args()
    if not 1 <= args.limit <= 20 or not 0 <= args.offset <= 300:
        parser.error("--limit must be 1..20 and --offset 0..300")
    p = private_dir()
    cfg = json.loads(private_read(p / "service-config.json"))
    models = [m for m in load(p, cfg) if not args.provider or m["provider"] == args.provider]
    if not args.run:
        for i, m in enumerate(models):
            print(i, m["provider"], m["model"], "NOT_TESTED_BY_THIS_COMMAND")
        print("No inference sent. Add --run to test within quota.")
        return
    for row in certify(p, cfg, models[args.offset:], args.limit):
        print(*row)


if __name__ == "__main__":
    main()
