# Provider error isolation

The previous router applied a provider-wide cooldown to every HTTP 400 or 404.
For OpenRouter, an explicit structured error naming the requested model as
unavailable now cools that model for 24 hours. Unknown, malformed or ambiguous
errors still cool the provider. Authentication, payment and rate-limit errors
remain provider-wide. Existing cooldowns are never cleared or shortened.

The worker records the exact HTTP status category without storing response bodies
or credentials. The smoke tool distinguishes invalid JSON, patch schema,
Python syntax and incorrect results. Its checks remain strict.

The previous OpenRouter event was recorded only as `http_error`, so its exact
HTTP status and cause cannot be recovered. The prior Cloudflare response was
not retained. These changes do not establish that either provider will succeed.

The WSL installer checks the pinned runtime, local feature receipts, idle queue,
sandbox and offline regression suites before switching. The target also
includes the design-bound admission and bounded model-routing changes from
the design branch. Before switching, the installer validates the installed
catalog and its pinned contracts against the new design gate. It preserves
the existing queue, quota ledger and cooldowns. It does not send inference requests.
If new state appears during a failed switch, it stops for reconciliation rather
than restoring stale state.
