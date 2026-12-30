# Hybrid Worker token usage

The local dashboard at http://127.0.0.1:8765/ shows provider-reported token
counts captured from the worker's existing responses. No extra inference or
billing requests are made for monitoring. Existing free-only admission and
quota reservations remain unchanged.

## Measurements

- Gemini reads usageMetadata, including prompt, candidates, total, cached
  content, thoughts and tool input tokens.
- Groq, OpenRouter, NVIDIA and Kilo read compatible usage counters when present.
- Cloudflare reads usage from the response or its result object.
- Cohere preserves actual token counts and billed units separately.
- Ollama reads prompt_eval_count and eval_count. A total computed from the two
  reported components is marked sum_components.

A missing count remains unknown. Totals can be incomplete when some requests
omit usage. Counts for cached or reasoning tokens may be subsets of other
counts. Billed units do not establish that money was charged. Responses rejected
by the worker can still contain usage and are recorded. Network failures and
crashes can leave no usage or pending receipts. Historical quota reservations
are not converted into actual usage. Usage outside this worker is not visible.

## Dashboard

Use the 24-hour, 7-day, 30-day and all-time links. Expand the sections for
providers, models, tasks, recent receipts and daily UTC totals. The local
read-only endpoint /api/usage?period=24h returns the same aggregates and coverage.
The UI refreshes every 30 seconds. Only the local loopback address is served.

## Storage and upgrade

The additive usage_receipts table is in the existing ledger.db. It stores opaque
request hashes, model and task identifiers, timestamps, state and numerical
counters. It does not store prompts, responses or API keys. The quota tables
remain authoritative for admission. Missing telemetry never causes a new
inference request or changes a quota decision.

The installer verifies the pinned checkout and runs offline regression tests.
It waits for an idle queue, switches the existing worker and dashboard user
services, and checks their state. The original runtime, configuration and
quota history are retained. The known Cloudflare canary campaign is wrapped
only when its installed runner exactly matches the reviewed source. Its
schedule, manifest and reservations remain unchanged. Other external or older
processes are outside the coverage. If installation fails, inspect the
service journals before retrying.
