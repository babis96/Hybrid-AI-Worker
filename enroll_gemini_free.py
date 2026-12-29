#!/usr/bin/env python3
"""Enroll the three reviewed Gemini models using conservative shared limits."""
import json
import sys
import time
from configure_multi_models import discover
from multi_models import MODES, read_registry, validate
from oauth_transport import private_dir, private_read, private_write

MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash")
LIMITS = dict(requests_minute=5, requests_day=20, tokens_minute=250000,
              tokens_day=5000000, units_day=20)


def enroll(p, confirm=input, catalog=discover):
    cfg = json.loads(private_read(p / "service-config.json"))
    if cfg.get("free_only") is not True or cfg.get("billing_disabled_confirmed") is not True:
        raise ValueError("Free-only configuration is not confirmed")
    key = private_read(p / "gemini.key").strip()
    if not key:
        raise ValueError("Existing Gemini key missing")
    available = catalog("gemini", key)
    if not set(MODELS).issubset(available):
        raise ValueError("One or more selected models are absent from the current catalog")
    print("Selected:", ", ".join(MODELS))
    print("Shared ceiling: 5 requests/minute, 20/day. Verify Free Tier and billing disabled.")
    if confirm("Type FREE to save: ").strip() != "FREE":
        print("Cancelled. No changes.")
        return False
    path = p / "multi-models.json"
    registry = json.loads(read_registry(path)) if path.exists() else dict(version=1, models=[])
    validate(registry)
    now = int(time.time())
    rows = [dict(provider="gemini", model=m, group="gemini-default", mode=MODES["gemini"],
                 verified_at=now, expires_at=now + 30 * 86400, zero_cost_confirmed=True,
                 enabled=True, limits=LIMITS, max_output_tokens=4096,
                 max_input_bytes=65536, units_per_call=1) for m in MODELS]
    result = dict(version=1, models=[m for m in registry["models"] if m["provider"] != "gemini"] + rows)
    validate(result, now)
    private_write(path, json.dumps(result, indent=2) + "\n")
    print("Saved 3 Gemini models. No inference was sent.")
    return True


if __name__ == "__main__":
    try:
        if not enroll(private_dir()):
            sys.exit(1)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("Enrollment stopped:", type(e).__name__, file=sys.stderr)
        sys.exit(1)
