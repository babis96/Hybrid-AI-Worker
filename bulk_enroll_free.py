#!/usr/bin/env python3
"""Enroll remaining providers locally. Existing Gemini and other entries are preserved."""
import argparse
import getpass
import json
import re
import sys
import time
import warnings

from configure_multi_models import discover
from multi_models import (MODES, invoke, local_digest, read_registry, review_cloudflare,
                          valid_patch, validate)
from oauth_transport import private_dir, private_read, private_write

ORDER = ("groq", "openrouter", "nvidia", "cloudflare", "ollama", "cohere")
LINKS = {
    "groq": "https://console.groq.com/keys",
    "openrouter": "https://openrouter.ai/keys",
    "nvidia": "https://build.nvidia.com/",
    "cloudflare": "https://dash.cloudflare.com/profile/api-tokens",
    "ollama": "http://127.0.0.1:11434",
    "cohere": "https://dashboard.cohere.com/api-keys",
}
DEFAULTS = {"openrouter": "rpm=10 rpd=40 tpm=250000",
            "ollama": "rpm=1 rpd=100 tpm=250000"}


def profile(provider, raw):
    fields = {}
    for pair in raw.split():
        name, sep, value = pair.partition("=")
        if not sep or name in fields or name not in ("rpm", "rpd", "tpm", "tpd", "input", "output", "units"):
            raise ValueError("invalid limits")
        if not value.isdigit() or not 1 <= int(value) <= 1000000000:
            raise ValueError("invalid limit")
        fields[name] = int(value)
    if not all(k in fields for k in ("rpm", "rpd", "tpm")):
        raise ValueError("missing limits")
    if provider == "cloudflare" and "units" not in fields:
        raise ValueError("verified maximum neurons per call required")
    if provider != "cloudflare" and "units" in fields:
        raise ValueError("unexpected units")
    rpm, rpd, tpm = min(fields["rpm"], 15), min(fields["rpd"], 450), min(fields["tpm"], 250000)
    out = min(fields.get("output", max(1, tpm // 8)), 4096)
    maxinput = min(fields.get("input", 65536), 65536, (tpm - out - 2048) // 2)
    if maxinput < 128 or out < 1:
        raise ValueError("token limit too small")
    units = fields.get("units", 1)
    if provider == "cloudflare":
        rpd = min(rpd, 8000 // units)
        if rpd < 1:
            raise ValueError("unit bound exceeds free allowance")
    tpd = min(fields.get("tpd", rpd * tpm), 1000000000)
    limits = dict(requests_minute=rpm, requests_day=rpd, tokens_minute=tpm, tokens_day=tpd,
                  units_day=8000 if provider == "cloudflare" else rpd)
    if tpd < 2 * maxinput + out + 2048:
        raise ValueError("daily token budget smaller than a maximum request")
    return limits, out, maxinput, units


def select(candidates, answer):
    if answer == "all":
        return candidates[:]
    indexes = sorted({int(x.strip()) - 1 for x in answer.split(",")})
    if not indexes or any(i < 0 or i >= len(candidates) for i in indexes):
        raise ValueError("invalid selection")
    return [candidates[i] for i in indexes]


def save(p, provider, chosen, limits, out, maxinput, units, key, account=None, digests=None):
    path = p / "multi-models.json"
    registry = json.loads(read_registry(path)) if path.exists() else dict(version=1, models=[])
    validate(review_cloudflare(registry)[0])
    now = int(time.time())
    rows = []
    for model in chosen:
        row = dict(provider=provider, model=model, group=provider + "-default", mode=MODES[provider],
                   verified_at=now, expires_at=now + 30 * 86400, zero_cost_confirmed=True, enabled=True,
                   limits=limits, max_output_tokens=out, max_input_bytes=maxinput, units_per_call=units)
        if account:
            row["account_id"] = account
        if digests:
            row["digest"] = digests[model]
        rows.append(row)
    result = dict(version=1, models=[m for m in registry["models"] if m["provider"] != provider] + rows)
    validate(dict(version=1, models=rows), now)
    validate(review_cloudflare(result)[0], now)
    keypath = p / (provider + ".key")
    if provider != "ollama" and not keypath.exists():
        private_write(keypath, key)
    private_write(path, json.dumps(result, indent=2) + "\n")


def hidden_key(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt).strip()


def enroll(p, provider, ask=input, catalog=discover, digest=local_digest, getkey=hidden_key):
    print("\n" + provider.upper(), LINKS[provider])
    if provider == "cohere":
        print("Trial keys are unsuitable for continuous production. Continue only with explicit free production rights.")
        if ask("Type COHERE_FREE_PRODUCTION if approved, or Enter to skip: ").strip() != "COHERE_FREE_PRODUCTION":
            return False
    if provider == "nvidia":
        print("Free endpoints are for development. Check permitted use and account access.")
    if provider == "ollama":
        print("Existing local server only. Disable cloud with OLLAMA_NO_CLOUD=1 and restart Ollama first.")
        if ask("Type LOCAL to confirm cloud is disabled, or Enter to skip: ").strip() != "LOCAL":
            return False
        key = ""
    else:
        keypath = p / (provider + ".key")
        key = private_read(keypath).strip() if keypath.exists() else getkey(provider + " API key (hidden, empty skips): ")
        if not key:
            return False
        if len(key) > 65536 or any(c.isspace() for c in key):
            raise ValueError("invalid key")
    account = ask("Cloudflare account ID: ").strip().lower() if provider == "cloudflare" else None
    candidates = catalog(provider, key, account)
    if not candidates:
        print("No suitable text models found.")
        return False
    for i, model in enumerate(candidates, 1):
        print(i, model)
    print("Choose only models verified free and permitted for this account. Enter skips.")
    selection = ask("Numbers separated by commas, or all if every listed model is verified: ").strip().lower()
    if not selection:
        return False
    chosen = select(candidates, selection)
    if provider == "cloudflare":
        print("Include units=<maximum neurons per call> for the chosen models and bounds.")
    print("Enter account limits as rpm=N rpd=N tpm=N; optional tpd=N input=N output=N.")
    print("Caps are local safety limits. Use the smallest applicable limits across selected models.")
    default = DEFAULTS.get(provider)
    raw = ask("Limits" + (" [" + default + "]" if default else "") + ": ").strip() or default
    if not raw:
        return False
    limits, out, maxinput, units = profile(provider, raw)
    if provider == "cloudflare":
        from cloudflare_policy import required_units
        minimum = max(required_units(m, maxinput, out) for m in chosen)
        if units < minimum:
            raise ValueError("Cloudflare units must be at least " + str(minimum) + " for these bounds")
    print("Local caps:", json.dumps(limits, sort_keys=True),
          "max input bytes:", maxinput, "max output tokens:", out, "units/call:", units)
    print("Check free eligibility, account billing/overage disabled, and these bounds before saving.")
    if ask("Type FREE to confirm and save, or Enter to skip: ").strip() != "FREE":
        return False
    digests = {m: digest(m) for m in chosen} if provider == "ollama" else None
    save(p, provider, chosen, limits, out, maxinput, units, key, account, digests)
    print("Saved", len(chosen), provider, "models. No inference sent.")
    return True


def smoke(p, providers):
    import ast
    import hashlib
    from multi_models import load
    cfg = json.loads(private_read(p / "service-config.json"))
    models = load(p, cfg)
    from unified_budget import open_budget
    from quota_reconciliation import reconcile
    b = open_budget(p)
    reconcile(p, models)
    source = "VALUE = 1\n"
    sha = hashlib.sha256(source.encode()).hexdigest()
    payload = json.dumps(dict(objective="Change VALUE to 2.", files=[
        dict(path="sample.py", before_sha256=sha, source=source)]))
    for provider in providers:
        choices = [m for m in models if m["provider"] == provider and len(payload.encode()) <= m["max_input_bytes"]]
        if not choices:
            print(provider, "SKIP no eligible model")
            continue
        m = choices[0]
        ticket = "enroll-smoke:" + provider + ":" + str(time.time_ns())
        bound = 2 * len(payload.encode()) + m["max_output_tokens"] + 2048
        if bound > 250000 or not b.reserve(m, ticket, bound, shared=True):
            print(provider, "SKIP quota")
            continue
        try:
            key = "" if provider == "ollama" else private_read(p / (provider + ".key")).strip()
            raw = invoke(m, key, payload)
            ok = valid_patch(raw, payload)
            if ok:
                replacement = json.loads(raw)[0]["replacement"]
                ok = ast.dump(ast.parse(replacement)) == ast.dump(ast.parse("VALUE = 2"))
            print(provider, "SMOKE PASS" if ok else "SMOKE FAIL", m["model"])
            b.outcome(m, ok, 0 if ok else 60)
            b.record(m, ticket, "pass" if ok else "invalid", 0)
        except Exception as e:
            b.outcome(m, False, 60)
            b.record(m, ticket, "network", 0)
            print(provider, "SMOKE FAIL", type(e).__name__)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-smoke", action="store_true")
    args = parser.parse_args()
    p = private_dir()
    cfg = json.loads(private_read(p / "service-config.json"))
    if cfg.get("free_only") is not True or cfg.get("billing_disabled_confirmed") is not True:
        raise SystemExit("Free-only billing confirmation missing.")
    saved = []
    for provider in ORDER:
        print("\nNext:", provider, LINKS[provider])
        if input("Type SETUP to configure, or Enter to skip: ").strip() != "SETUP":
            continue
        try:
            if enroll(p, provider):
                saved.append(provider)
        except Exception as e:
            print("Skipped:", provider, type(e).__name__)
    if saved and not args.no_smoke:
        print("Synthetic smoke tests use one free inference per newly saved provider.")
        if input("Type TEST to run, or Enter to skip: ").strip() == "TEST":
            smoke(p, saved)
    print("Finished. Newly enrolled providers:", ", ".join(saved) or "none")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nStopped. Previously saved providers remain configured.")
        sys.exit(1)

