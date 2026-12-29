#!/usr/bin/env python3
"""Local, interactive free-only model enrollment. No inference is performed."""
import getpass
import json
import re
import sys
import time
import urllib.parse
from decimal import Decimal, InvalidOperation
from pathlib import Path

from multi_models import (PROVIDERS, MODES, LIMITS, valid_model, validate,
                          request_json, read_registry, review_cloudflare, local_json, local_digest)
from oauth_transport import private_dir, private_read, private_write

ORDER = ("gemini", "groq", "openrouter", "nvidia", "cohere", "cloudflare", "ollama", "kilo")
CATALOG = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
    "groq": "https://api.groq.com/openai/v1/models",
    "openrouter": "https://openrouter.ai/api/v1/models",
    "kilo": "https://ai-gateway.kilo.ai/api/v1/models",
    "nvidia": "https://integrate.api.nvidia.com/v1/models",
    "cohere": "https://api.cohere.com/v1/models",
}
EXCLUDE = re.compile(r"embed|rerank|moderation|guard|whisper|transcri|tts|speech|audio|image|vision|translate|robot|reward", re.I)


def zero_price(value):
    try:
        n = Decimal(str(value))
        return n.is_finite() and n == 0
    except (InvalidOperation, ValueError):
        return False


def discover(provider, key, account=None, fetch=request_json):
    if provider not in PROVIDERS:
        raise ValueError("provider")
    if provider == "ollama":
        names = []
        for row in local_json("/api/tags").get("models") or []:
            name = row.get("name", "")
            if valid_model(provider, name) and not EXCLUDE.search(name):
                try:
                    local_digest(name)
                    names.append(name)
                except ValueError:
                    continue
        return sorted(set(names))
    if provider == "cloudflare":
        if not isinstance(account, str) or not re.fullmatch(r"[a-f0-9]{32}", account):
            raise ValueError("account")
        base = "https://api.cloudflare.com/client/v4/accounts/" + account + "/ai/models/search"
        url = base + "?task=Text+Generation&per_page=100&page=1"
    else:
        url = CATALOG[provider]
    found, seen = set(), set()
    for page in range(20):
        if url in seen:
            raise ValueError("catalog pagination loop")
        seen.add(url)
        data = fetch(url, key)
        if provider == "gemini":
            rows = data.get("models") or []
            for row in rows:
                if "generateContent" in (row.get("supportedGenerationMethods") or []):
                    found.add(str(row.get("name", "")).removeprefix("models/"))
            token = data.get("nextPageToken")
            if not token:
                break
            url = CATALOG[provider] + "&" + urllib.parse.urlencode({"pageToken": token})
        elif provider == "cohere":
            for row in data.get("models") or []:
                if "chat" in [str(x).lower() for x in row.get("endpoints") or []]:
                    found.add(row.get("name", ""))
            token = data.get("next_page_token")
            if not token:
                break
            url = CATALOG[provider] + "?" + urllib.parse.urlencode({"page_token": token})
        elif provider == "cloudflare":
            if data.get("success") is not True:
                raise ValueError("catalog rejected")
            for row in data.get("result") or []:
                found.add(row.get("name", ""))
            info = data.get("result_info") or {}
            if page + 1 >= int(info.get("total_pages", 1)):
                break
            url = base + "?" + urllib.parse.urlencode(
                {"task": "Text Generation", "per_page": 100, "page": page + 2})
        else:
            for row in data.get("data") or []:
                model = row.get("id", "")
                if provider == "openrouter":
                    price = row.get("pricing") or {}
                    modality = (row.get("architecture") or {}).get("output_modalities") or []
                    if not (zero_price(price.get("prompt")) and zero_price(price.get("completion"))
                            and zero_price(price.get("request", 0)) and "text" in modality):
                        continue
                if provider == "kilo":
                    price = row.get("pricing") or {}
                    if not (zero_price(price.get("prompt")) and zero_price(price.get("completion"))
                            and zero_price(price.get("request", 0))):
                        continue
                if provider == "groq" and row.get("active") is False:
                    continue
                found.add(model)
            break
    return sorted(m for m in found if valid_model(provider, m) and not EXCLUDE.search(m))


def number(label, upper):
    value = int(input(label + " (1-" + str(upper) + "): ").strip())
    if not 1 <= value <= upper:
        raise ValueError("limit out of range")
    return value


def enroll(p, provider):
    key_path = p / (provider + ".key")
    if provider == "ollama":
        print("Use an existing local Ollama server with OLLAMA_NO_CLOUD=1 and restart it first.")
        if input("Type LOCAL to confirm cloud is disabled on this server: ").strip() != "LOCAL":
            return
        key = ""
    else:
        key = private_read(key_path).strip() if key_path.exists() else ""
        if not key:
            key = getpass.getpass(provider + " API key (hidden, empty cancels): ").strip()
        if not key or len(key) > 65536 or any(c.isspace() for c in key):
            raise ValueError("invalid or empty key")
    account = input("Cloudflare account ID: ").strip().lower() if provider == "cloudflare" else None
    print("Reading model catalog only. This does not verify billing or inference access.")
    candidates = discover(provider, key, account)
    if not candidates:
        print("No eligible text candidates found.")
        return
    for i, model in enumerate(candidates, 1):
        print(str(i) + " " + model)
    selected = input("Select numbers separated by commas, or all after reviewing free eligibility: ").strip()
    if not selected:
        return
    indexes = list(range(len(candidates))) if selected == "all" else sorted(
        {int(n.strip()) - 1 for n in selected.split(",")})
    if not indexes or any(i < 0 or i >= len(candidates) for i in indexes):
        raise ValueError("invalid selection")
    print("Verify selected models and account in the provider dashboard. No paid plan, billing or overage may be enabled.")
    print("Cohere trial is not eligible for continuous production. Verify free production rights.")
    print("NVIDIA credits may expire. Cloudflare units require a verified upper bound.")
    if provider == "kilo":
        print("Confirm no BYOK keys, paid balance or organization guardrails can incur charges.")
        if input("Type NO-BYOK to confirm these account conditions: ").strip() != "NO-BYOK":
            print("Nothing changed.")
            return
    if input("Type FREE to confirm all selected models are zero-cost on this account: ").strip() != "FREE":
        print("Nothing changed.")
        return
    limits = {k: number(k, 1000000000) for k in LIMITS}
    if provider == "cloudflare" and limits["units_day"] > 10000:
        raise ValueError("Cloudflare daily limit exceeds free allocation")
    maxout = number("max_output_tokens", 8192)
    maxinput = number("max_input_bytes", 65536)
    units = number("maximum units per request", limits["units_day"]) if provider == "cloudflare" else 1
    registry_path = p / "multi-models.json"
    registry = json.loads(read_registry(registry_path)) if registry_path.exists() else {"version": 1, "models": []}
    validate(review_cloudflare(registry)[0])
    now = int(time.time())
    rows = []
    for i in indexes:
        row = dict(provider=provider, model=candidates[i], group=provider + "-default",
                   mode=MODES[provider], verified_at=now, expires_at=now + 30 * 86400,
                   zero_cost_confirmed=True, enabled=True, limits=limits,
                   max_output_tokens=maxout, max_input_bytes=maxinput, units_per_call=units)
        if provider == "kilo":
            row["kilo_no_paid_routes_confirmed"] = True
        if account:
            row["account_id"] = account
        if provider == "ollama":
            row["digest"] = local_digest(candidates[i])
        rows.append(row)
    combined = [m for m in registry["models"] if m["provider"] != provider] + rows
    result = {"version": 1, "models": combined}
    validate({"version": 1, "models": rows}, now)
    validate(review_cloudflare(result)[0], now)
    # Write credential before registry so a crash cannot enable a missing key.
    if provider != "ollama" and not key_path.exists():
        private_write(key_path, key)
    private_write(registry_path, json.dumps(result, indent=2) + "\n")
    print("Enrolled", len(rows), "models for", provider, "for 30 days. No inference was called.")


def main():
    p = private_dir()
    cfg = json.loads(private_read(p / "service-config.json"))
    if cfg.get("free_only") is not True or cfg.get("billing_disabled_confirmed") is not True:
        raise SystemExit("Free-only billing confirmation missing.")
    while True:
        print("\nProviders:", ", ".join(ORDER), "| quit")
        provider = input("Provider: ").strip().lower()
        if provider in ("quit", ""):
            break
        if provider not in PROVIDERS:
            print("Unknown provider.")
            continue
        if provider != "gemini" and not (p / "multi-models.json").exists() and (p / "gemini.key").exists():
            print("Enroll Gemini first to keep the current route, or type REPLACE to switch without it.")
            if input("Confirmation: ").strip() != "REPLACE":
                continue
        try:
            enroll(p, provider)
        except (ValueError, OSError, KeyError, TypeError) as e:
            print("Enrollment stopped:", type(e).__name__, "(no inference sent)")
        except Exception as e:
            print("Catalog unavailable:", type(e).__name__)
    print("Configuration finished.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nConfiguration cancelled.")
        sys.exit(1)

