#!/usr/bin/env python3
"""Meter the existing pinned Cloudflare campaign without changing its manifest."""
import argparse
import hashlib
from pathlib import Path
import runpy
import sys

from worker_dashboard import RUNTIME_SHA, verify_runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--runner", type=Path, required=True)
    parser.add_argument("--meter-sha", required=True)
    args = parser.parse_args()
    new = verify_runtime(Path(__file__).resolve().parents[1], args.meter_sha)
    old = verify_runtime(args.runtime, RUNTIME_SHA)
    runner = args.runner.resolve(strict=True)
    if runner.read_bytes() != (new / "scheduled_canaries.py").read_bytes():
        raise ValueError("Campaign runner differs from reviewed source")
    sys.path.insert(0, str(new))
    from usage_meter import measure, observe
    from scheduled_canaries import ticket_for
    sys.path.insert(0, str(old))
    import multi_models
    original = multi_models.invoke
    transport = multi_models.request_json
    def metered(model, key, payload):
        if model["provider"] != "cloudflare":
            raise ValueError("Unexpected campaign provider")
        ticket = ticket_for(model)
        def record_response(*a, **kw):
            return observe(transport(*a, **kw))
        with measure(Path.home() / ".config/hybrid-worker/ledger.db", ticket,
                     model["provider"], model["model"], kind="canary"):
            return original(model, key, payload, transport=record_response)
    multi_models.invoke = metered
    sys.argv = [str(runner), "--tick", "--runtime", str(old)]
    runpy.run_path(str(runner), run_name="__main__")


if __name__ == "__main__":
    main()
