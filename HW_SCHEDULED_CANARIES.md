# Scheduled Cloudflare canaries

This finite campaign tests four previously deferred Cloudflare models:
`gpt-oss-20b`, `qwen2.5-coder-32b-instruct`, `qwen3.8-27b` and
`glm-4.7-flash`. It uses the existing pinned worker runtime, free-only
registry, atomic quota ledger and cooldown policy. It never resets limits.

The user timer checks hourly, makes at most two dispatches per tick and at
most one per target over the campaign. It expires 72 hours after installation.
Reservations and events in the existing ledger are the receipts. A reservation
without an event is marked uncertain and is never automatically repeated.
An error response is also terminal for that target. The timer disables itself
when all targets have receipts or the campaign expires.

When shared logging is enabled, sanitized results are appended to the existing
Google Log using a stable marker. If publication fails, the timer retries
publication without repeating the inference. The worker service is untouched.
The timer runs only while the WSL user systemd manager is running. Local
free-only attestations do not independently verify account billing.

Install with `python3 -B scheduled_canaries.py --install --runtime PATH`
after checking the file checksum. The install requires the pinned runtime,
the existing worker service and all four targets in its eligible registry.
Inspect with `systemctl --user status hybrid-worker-cf-canary-v1.timer` and
`journalctl --user -u hybrid-worker-cf-canary-v1.service -n 40 --no-pager`.
To stop it, disable the timer and stop the service with `systemctl --user`.
The campaign manifest and ledger receipts remain for audit. Reinstallation
does not extend the deadline.
