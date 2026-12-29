# Provider registry and adapter design

Scope HW-TB-033–040. This is a specification of local admission controls. Account eligibility remains externally verified and can expire.

## HW-TB-033 — Registry

Represent each model with provider, model ID, capabilities, transport, limits, entitlement mode, verification time and expiry. Keep discovery separate from eligibility. Validate private configuration on load and reject duplicate identities, invalid bounds and unknown providers. Retain the previous registry when an enrollment fails.

## HW-TB-034 — Gemini

Use the existing GenerateContent transport with explicit free confirmation, bounded output and shared reservations. Validate response shape and completion status. Treat authentication and billing failures as provider pauses. API eligibility requires its own evidence. Test synthetic responses, missing candidates, redirects and quota rejection.

## HW-TB-035 — Groq

Keep curl and HTTP paths under the same request and error contract. Enforce timeouts, TLS and redirect rejection. Parse supported JSON responses, reject unexpected streaming content until a streaming contract is implemented. Honor rate headers conservatively. Test transport parity using mocked responses and no network calls.

## HW-TB-036 — OpenRouter

Admit only verified zero-price text models. Enforce zero maximum provider price and disable paid fallback in the request policy. Validate the returned model and response shape. Refuse ambiguous price or routing metadata. Test a free model, a paid model and a fallback attempt.

## HW-TB-037 — Cloudflare

Bind the reviewed model rate and maximum input/output size to a conservative unit reservation. Reject unknown or paid model rates. Keep account free allocation and stricter local cap in the entitlement record. Quarantine underfunded entries. Test rate-table changes and unit exhaustion. Provider billing must be verified separately.

## HW-TB-038 — NVIDIA and Cohere

Require explicit account rights for the intended use and an expiry. Development-only and trial-only access cannot authorize continuous production. Admit only reviewed endpoints and models. Test expired rights and a production task against a trial account.

## HW-TB-039 — Ollama

Use only the loopback endpoint with cloud disabled and an already installed model. Pin the model digest, check host memory and bound execution time. Reject digest drift, remote hosts and automatic downloads. Local compute and electricity remain host costs.

## HW-TB-040 — Other candidates

Assess each candidate against official terms, permitted usage, hard spending controls, rate units, API compatibility, license and maintenance burden. Record source date and account evidence. Keep unverified candidates disabled. Reassess on expiry or policy change. No enrollment or live calls are authorized by this design.
