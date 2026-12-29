# Hybrid Worker multi-model self-development

## Scope and operation

The existing self-development queue, sandbox, independent regression gates, local
feature ref and shared Google Log remain in use. No new repository or paid
subscription is required. The multi-model router applies to the bounded
self-development lane. Existing separately approved task lanes retain their
previous dispatch behavior.

| Provider | Discovery and execution | Free-only condition |
| --- | --- | --- |
| Gemini | GenerateContent models and API | Account free tier with billing disabled |
| Groq | OpenAI-compatible catalog and chat | Verified free account and limits |
| OpenRouter | Zero-price text catalog and chat | Free IDs, zero max price, no paid fallback |
| NVIDIA | Build model catalog and chat | Verified free endpoint and permitted account use |
| Cohere | Chat-capable catalog and v2 chat | Free production rights explicitly verified; trial is ineligible for continuous production |
| Cloudflare | Account model search and Workers AI | Free allocation, known paid models excluded, verified worst-case units per call |
| Ollama | Installed local completion models and local chat | Existing local server with cloud disabled; pinned model digest |

A catalog entry is a candidate, not proof of free access. Enrollment is local
and interactive. The operator verifies the account and each selected model,
sets actual conservative shared limits and confirms zero cost. Attestations
expire after 30 days. No paid plan, billing method, credit purchase, account
creation, model download or cloud model is enabled by the installer. Provider
terms and quotas change. NVIDIA credits may expire; Cohere trial accounts
cannot be used for production. The Google AI Plus subscription alone does not
establish API billing status.

## Dispatch and limits

Each task rotates its starting model deterministically, tries distinct providers
first and makes at most three inference attempts. Invalid patches cool down the
individual model. Authentication, billing and request errors cool down the
provider for 24 hours; transient errors cool down for one minute. Results still
pass the existing patch policy and independent sandbox tests. Failures never
promote code. Quota reservations are atomic in SQLite and survive restarts.
All models from one provider share the same account group and rolling limits.
The pre-existing shared 450-call daily ledger and 15-call/minute gate still
apply across the worker. Requests are conservatively reserved and never
refunded after dispatch failures. Local Ollama requests also count against the
shared ceiling. The per-provider token bounds are estimates, so configure
limits below the provider's published limits and leave room for other usage.
Provider limits cannot enforce billing in a remote account. Keep billing and
overage disabled in the provider dashboard.

Cloudflare usage is measured using the operator-supplied worst-case units per
request, capped at 10,000 units per day. Only enable a model if that bound
covers the configured maximum input and output and the account remains free.
Ollama must run with cloud disabled and uses only 127.0.0.1:11434. The worker
checks the installed digest before inference. No automatic downloads occur.
Local inference consumes CPU/GPU, memory and electricity.

## Deployment and enrollment

The pinned installer verifies the prior runtime and free-only configuration,
requires an idle queue, runs offline regression tests and checks the sandbox.
It creates a separate systemd user drop-in and rolls it back if startup fails.
It does not rewrite the backlog, change the local feature branch, or push to
main. The old runtime remains on disk. Existing workers use the legacy routing
until a private model registry is enrolled.

Run the included configure_multi_models.py in an interactive terminal after
installation. Start with Gemini to retain the current route. Select all only
after checking the account's free eligibility. Other providers need their own
keys. Keys are read without echo and stored under the existing private
configuration directory. Never paste keys into chat or commit them. For
Ollama, first disable cloud on the existing server and restart that server.
No inference is sent by enrollment. Enter limits using the provider dashboard,
including available requests/minute, requests/day, tokens/minute, tokens/day
and units/day. Non-Cloudflare units are requests. Use conservative limits
after accounting for usage by other apps and for legacy calls already made.
The registry is replaced atomically. Re-enrollment replaces only that provider's
models. Renew before expiration. Changing account on the same provider requires
reconciliation of its persistent quota database before use.

Run multi_models.py from the installed runtime for local status. When enabled,
the existing shared log receives aggregate HW_MULTI_HEALTH markers at most
every six hours. Model-level counters are local and reflect response format
acceptance, not full task certification. Full task results continue to use
HW_SELF_RESULT markers. Existing scheduled monitoring should read these markers
and avoid adding unreviewed code or claiming a live PASS without task evidence.

## References

- https://ai.google.dev/gemini-api/docs/rate-limits
- https://console.groq.com/docs/rate-limits
- https://openrouter.ai/docs/features/provider-routing
- https://docs.nvidia.com/nemo-helix/v0.8/documentation/models-and-inference/run-inference/
- https://docs.cohere.com/docs/rate-limits
- https://developers.cloudflare.com/workers-ai/platform/pricing/
- https://docs.ollama.com/faq
