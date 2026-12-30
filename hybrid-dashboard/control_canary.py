#!/usr/bin/env python3
"""Apply operator controls to the existing finite Cloudflare campaign."""
import argparse
import importlib.util
from pathlib import Path
import sys




def can_dispatch(dbpath, provider, model):
    from contextlib import closing
    import worker_control as ctl
    with closing(ctl.connect(dbpath, "ro")) as db:
        return not ctl.state_in(db)["dispatch_paused"] and ctl.allowed_in(db, provider, model)

def main():
    from worker_dashboard import RUNTIME_SHA, verify_runtime
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--runner", type=Path, required=True)
    parser.add_argument("--control-sha", required=True)
    args = parser.parse_args()
    new = verify_runtime(Path(__file__).resolve().parents[1], args.control_sha)
    old = verify_runtime(args.runtime, RUNTIME_SHA)
    runner = args.runner.resolve(strict=True)
    if runner.read_bytes() != (new / "scheduled_canaries.py").read_bytes():
        raise ValueError("Campaign runner differs from reviewed source")
    sys.path.insert(0, str(new))
    import worker_control as ctl
    from usage_meter import measure, observe
    sys.path.insert(0, str(old))
    import multi_models
    original = multi_models.invoke
    transport = multi_models.request_json
    path = Path.home() / ".config/hybrid-worker"
    dbpath = path / "service-backlog.db"
    spec = importlib.util.spec_from_file_location("hybrid_existing_campaign", runner)
    campaign = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(campaign)
    dispatch = campaign.dispatch

    def controlled(p, model, *args, **kwargs):
        if not can_dispatch(dbpath, model["provider"], model["model"]):
            return "DEFERRED operator pause", False
        return dispatch(p, model, *args, **kwargs)

    def metered(model, key, payload):
        if model["provider"] != "cloudflare":
            raise ValueError("Unexpected campaign provider")
        def record_response(*a, **kw):
            return observe(transport(*a, **kw))
        with measure(path / "ledger.db", campaign.ticket_for(model),
                     model["provider"], model["model"], kind="canary"):
            return original(model, key, payload, transport=record_response)
    campaign.dispatch = controlled
    multi_models.invoke = metered
    return campaign.main(["--tick", "--runtime", str(old)])


if __name__ == "__main__":
    sys.exit(main())
