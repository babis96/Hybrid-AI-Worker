# GA-001 — Gemini free API worker audit

Status: partial static audit; runtime certification pending.

Reviewed: orchestrator_service.py, backlog.py, parallel_backlog.py, orchestrator.py, shared_budget.py, ledger.py, acceptance_budget.py, adversarial_budget.py, github_read.py, generic_gemini.py, gemini_transport.py, test_gemini_transport.py.

## Existing implementation
- orchestrator_service.api already invokes real_dispatch.execute with generic_gemini.generate, anchored edits, quality gate and daily_limit=2.
- ParallelBacklog claims eligible tasks atomically and prevents overlapping active file scopes.
- shared_budget.reserve uses SQLite BEGIN IMMEDIATE, unique identities, daily counters and rolling minute request/token bounds.
- Ledger reserves durable task identities and quarantines interrupted work.
- Service persists result receipts bound to reservation token and task digest; recovery checks both.
- GitHub delivery is opt-in and gated on PASS and approval.

## Confirmed gaps
1. Service free-tier and billing-disabled flags are operator attestations, not independent billing verification. Do not send live requests until confirmed.
2. Daily limit is hardcoded to 2 in service API path; ledger also caps AI reservations at 2. Shared budget uses UTC day and hardcoded rolling limits; verify provider reset semantics and all callers before changing.
3. Service admission calls q.add_task(id,row) without explicit priority or dependencies, despite queue support for both.
4. ParallelBacklog treats INTERRUPTED as active, potentially blocking a lane indefinitely; design explicit reconciliation without replaying unknown external effects.
5. Existing service supports only node-budget for ordinary approved tasks; broader suites need explicit trusted registration.
6. Service starts both provider lanes; an API-only deployment option should be explicit.

## Next verification
Inspect real_dispatch, cp_service, approved_scope, delivery_transaction and quota tests before changes. Run offline regression and end-to-end mocked transport tests, including concurrency, recovery, priority/dependencies and quota exhaustion. Live Gemini calls require independently confirmed free-only configuration. No live calls, CI runs or tests were executed in this audit. No PASS certification claimed.
