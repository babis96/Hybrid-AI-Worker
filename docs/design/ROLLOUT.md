# Operator experience, project adapters and rollout

Scope HW-TB-105–128.

## HW-TB-105 — Status contract

Expose versioned redacted status with observation time, runtime SHA, queue counts, current stage and blocked reason. Separate observed values from planned state. Mark stale data unknown.

## HW-TB-106 — Provider health

Show eligible models separately from actual successes and failures. Include cooldown and last observed time. Never expose credentials or prompts. Aggregate by provider for shared views.

## HW-TB-107 — Task timeline

Show attempt ID, dependency state, stage, receipt hashes and promotion disposition. Preserve historical failures. Link private evidence only in the authorized local view.

## HW-TB-108 — Budget view

Show reserved global and account usage, windows and remaining capacity. Label estimates and unknown external billing. Reject negative counters and warn on reconciliation mismatch.

## HW-TB-109 — Operator controls

Provide authenticated local pause, resume and review actions. Require explicit scope for changing entitlement or credentials. Record audit events. Resume only after safety checks.

## HW-TB-110 — Alerts

Deduplicate alerts by condition and affected scope. Escalate persistent storage, identity or quota conflicts. Suppress repeated unchanged healthy status. Include actionable redacted reason.

## HW-TB-111 — Diagnostics

Export a bounded redacted bundle with source SHA, schema version, health and evidence hashes. Exclude raw secrets, prompts and private paths. Verify export against synthetic secret markers.

## HW-TB-112 — Usability

Provide readable mobile and desktop status, keyboard access and clear unavailable states. Test stale heartbeat and paused queues. Label operator actions with their consequences.

## HW-TB-113 — Project interface

Define project inventory, approved scope, test selection, credential reference and delivery policy. Require a pinned commit and project ID. Reject unknown adapters.

## HW-TB-114 — QA Workstation

Map approved QA tasks to existing runner and verification interfaces. Preserve project-specific test contracts and private scope. Require explicit approval for delivery. Test synthetic QA fixtures first.

## HW-TB-115 — Repository adapter

Support pinned Python and Node repositories with bounded test commands. Validate regular files and approved paths. Use the same evidence envelope. Reject arbitrary shell commands.

## HW-TB-116 — Isolation

Partition credentials, worktrees, queue ownership and evidence by project. Share only explicitly global budget controls. Test cross-project access and conflicting repositories.

## HW-TB-117 — Portfolio scheduling

Allocate bounded capacity by priority, risk, age and expected verified value. Reserve fair access across projects. Measure wait time and starvation. Never bypass approvals to increase throughput.

## HW-TB-118 — Capability catalog

Version reusable skills with scope, source, license and independent test evidence. Require review before promotion. Revalidate on dependency changes and retain old versions.

## HW-TB-119 — Knowledge reuse

Cache public-safe technical knowledge by content hash and provenance. Set expiry and access boundaries. Exclude private project content from shared indexes. Test tenant isolation.

## HW-TB-120 — Integration conformance

Define adapter contract tests for authentication, idempotency, limits, timeout and receipt verification. Use synthetic fixtures. Enable a new integration only after review.

## HW-TB-121 — Offline matrix

Run pinned parent and candidate suites in supported environments. Record test counts, exits, hashes and failures. Compare like for like. Report historical exceptions explicitly.

## HW-TB-122 — WSL acceptance

Observe actual process identity, pinned SHA, sandbox probe and configuration on the target WSL host. Run an authorized bounded task and reconcile its receipt. Capture restart recovery.

## HW-TB-123 — Provider smoke

For each attested free provider, obtain approval for a bounded synthetic request and record quota delta and response validation. Verify external account controls separately. No call is implied by design completion.

## HW-TB-124 — Scheduled gate

Observe a native scheduled action run, matching Pending nonce, sandbox result and shared Log receipt. Check local manifest and armed tabs separately. Reject missing or contradictory evidence.

## HW-TB-125 — 24-hour endurance

Observe queue progress, restarts, quota and duplicate handling over 24 hours. Record gaps and all failures. Reconcile local reservations with account evidence.

## HW-TB-126 — 72-hour endurance

Extend observation to 72 hours with bounded interruption and recovery scenarios. Verify no duplicate external actions and no quota breaches. Preserve failed attempts.

## HW-TB-127 — Seven-day gate

Observe seven days of unattended operation under the same pinned configuration. Reconcile provider billing evidence and local ledger. Report actual uptime, verified throughput and downtime. Unknown billing prevents a zero-spend claim.

## HW-TB-128 — Release decision

Summarize scoped evidence, known limitations, rollback target and outstanding tasks. Require explicit release review for deployment. Record the approved SHA and conditions. Reopen affected gates after material changes.
