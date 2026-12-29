# Free multi-provider expansion

## Scope

The worker supports Gemini, Groq, OpenRouter, NVIDIA, Cohere, Cloudflare Workers AI and locally installed Ollama models. A catalog entry does not prove access, free billing or successful inference. Each account needs its own verified, expiring free-tier attestation. Paid plans, overage and trial-only access are not eligible. The worker does not create accounts, obtain keys or change provider billing.

The shared ledger caps API attempts at 450 per UTC day and 15 per rolling minute, with a 250,000-token rolling minute bound. Provider and account limits can be stricter. Requests are reserved before sending, including failed attempts. A single SQLite transaction reserves both the shared and provider limits. The legacy provider ledger is imported once while the old service is stopped. The installer exports accounting before restarting the old version on rollback. Do not run old enrollment or smoke scripts alongside the new worker.

Routing prefers healthier models and tries distinct providers first, with at most three attempts for a task. Authentication and rate errors trigger cooldowns. Events record status and elapsed time without prompts, credentials or response bodies. Provider limits, billing controls and actual access remain external dependencies.

## Cloudflare

Only the text models in `cloudflare_policy.py` are admitted. Review the current [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) before changing the table. The worker reserves an estimated upper bound with a 25% margin based on configured input and output limits. This estimate does not guarantee billing. Keep paid usage disabled and verify the allocation in the account dashboard.

Legacy unreviewed or underfunded Cloudflare entries are quarantined in memory and reported by the status command. The original registry is retained. Re-enroll only models verified free for the account, with a conservative units-per-call bound. Other malformed registry entries still stop admission.

## Self-development

The service checks the reviewed catalog and durable queue every 30 seconds. Remote catalog refresh is limited to once every six hours. The catalog is append-only and must descend from the pinned base. Its tests and allowed targets are checked before admission.

The installer enables two self-development slots by default. Only independent self-development tasks may share the free-API lane. Scheduled and ordinary tasks remain serial within their own lane. Conflicting paths are blocked. Promotion is serialized with a Git lock and compare-and-swap ref updates. A task may rebase onto a newer local feature ref only if its target and test have not changed. The live checkout and main are untouched.

A candidate must pass its trusted contract in the sandbox and a fresh verification run before promotion. The verifier checks scope, syntax and reported test evidence. This reduces false passes but is not a proof against malicious code that tampers with its own test process. Interrupted work is quarantined. Failed tasks pause further self-development until reviewed. A passing local feature commit is not automatically deployed.

The catalog expansion adds HW-SD-006 and HW-SD-007 after HW-SD-005. The two contracts are expected to fail on their respective pre-fix targets. Additional tasks require reviewed append-only catalog entries and independent tests. The existing scheduled review can add entries after verified results. Do not interpret a running service or a catalog listing as task completion.

## Installation

The pinned installer is `upgrade_expansion.py`. It expects the previous b290 runtime, a healthy writable WSL filesystem, sufficient free disk space, systemd user services, Git, curl and bubblewrap. Back up the WSL distribution and configuration first. Do not install on a filesystem reporting I/O errors or read-only mounts.

Run the installer from a checkout of the reviewed feature commit, passing its full SHA. It verifies the old running process, tests the new checkout offline, waits for an idle queue, backs up changed configuration, then switches the user service. It refuses to overwrite an existing override. Use `--serial` to retain one self-development slot. On failure it stops the new service, synchronizes quota history before rollback and restores the previous configuration where safe. If synchronization fails, the service stays stopped for recovery.

Example commands from the installed checkout

```sh
python3 -B multi_models.py
python3 -B certify_models.py
python3 -B certify_models.py --provider groq --offset 0 --limit 3 --run
```

The first two commands do not send inference. The final command explicitly sends up to three quota-accounted requests. Use the zero-based offsets shown by the listing to test additional models in batches of at most 20. A smoke pass proves only that synthetic request. Review actual task results in the existing shared Google Log and queue.

For enrollment use `configure_multi_models.py` or `bulk_enroll_free.py` in an interactive terminal. Keys are entered privately. Enrollment does not send inference until an explicit smoke test is selected. Local Ollama must already be healthy, installed and configured with cloud access disabled.

## Offline verification

```sh
python3 -B -m unittest test_expansion test_upgrade_expansion test_multi_models test_upgrade_multi_models test_provider_dispatch test_self_development test_self_queue test_generic_pipeline test_bulk_enroll_free test_groq_transport
```

The `test_self_*.py` catalog contracts intentionally fail until their respective target changes are made. They are executed by the self-development worker with their pinned target and test only. Offline tests do not verify account access, billing, WSL health or live model inference.
