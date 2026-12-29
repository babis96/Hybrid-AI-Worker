# Hybrid AI Worker architecture specification

Design scope HW-TB-001, 003–008. Baseline `8efa59924494fc3cdb9311d35afa05cb472d7439`. This specification describes the intended architecture. Source observations below do not establish deployment on the operator's host. Review is an author design review. Implementation and release require separate evidence.

## HW-TB-001 — System boundary and responsibilities

The worker accepts explicitly scoped tasks, reserves capacity, executes bounded checks, and records evidence. A provider proposes edits. Trusted local code controls admission, verification and promotion. The host owns the service, credentials, persistent state and network access. The shared Log records results. Pending is a single assignment slot for the Docs lane.

```mermaid
flowchart TD
  A[Approved tasks / Docs] --> B[Admission and durable queue]
  B --> C[Policy and quota ledger]
  C --> D[Eligible provider]
  D --> E[Untrusted proposal]
  E --> F[Sandbox and independent verifier]
  F --> G[Local feature ref or approved private delivery]
  G --> H[Receipt and shared Log]
  F --> H
  H --> B
```

| Component | Owner and interface | Failure behavior |
|---|---|---|
| Orchestrator | `orchestrator_service.py` admits work and dispatches lanes through the existing queue | Pause affected lane, persist reason, retain reservation and receipt |
| Queue | `parallel_backlog.py`, `self_queue.py` own claims, token and dependencies | Reject conflicting scopes and stale tokens |
| Policy | `task_policy.py` validates scope, source hashes and replacements | Reject malformed or stale proposals before execution |
| Provider | `multi_models.py`, `provider_dispatch.py` select eligible models after quota reservation | Defer on missing entitlement or capacity, never use paid fallback |
| Execution | `generic_executor.py` stages pinned inventory in bounded sandbox | Reject unavailable isolation and timeouts |
| Verification | `self_verifier.py`, `quality_gate.py` check evidence and scope | Preserve FAIL and do not promote |
| Git | `self_promotion.py`, `delivery_transaction.py` control ref updates | Reject unexpected parent or private-delivery policy failure |
| Docs | `google_docs_adapter.py`, `scheduled_batch.py` use revision checks and nonce matching | Preserve conflicting Pending and reread ambiguous writes |
| Host | `upgrade_direct.py` manages pinned service switching and reconciliation | Keep service stopped when new state makes rollback unsafe |

The service checkout, local self-development feature ref and public design branch have distinct ownership. The worker cannot change trusted tests or deploy its own changes. Public CI uses synthetic data. Credentials and private task material stay on authorized private infrastructure.

Acceptance scenarios include a valid scoped proposal with a positive executed count, stale source rejection, exhausted quota with no dispatch, sandbox failure with no promotion, and a crash after a reservation with no second external action on recovery. Verify each against queue, ledger and receipt state.

## HW-TB-003 — Legacy traceability

The following mapping connects original assignments to design specifications. It preserves original IDs and their independent execution histories. A mapping does not change original completion status.

| Original | Design |
|---|---|
| HW24-001 | HW-TB-002 |
| HW24-002 | HW-TB-033 |
| HW24-003 | HW-TB-026 |
| HW24-004 | HW-TB-030 |
| HW24-005 | HW-TB-028 |
| HW24-006 | HW-TB-098 |
| HW24-007 | HW-TB-099 |
| HW24-008 | HW-TB-021 |
| HW24-009 | HW-TB-055 |
| HW24-010 | HW-TB-104 |
| HW24-011 | HW-TB-069 |
| HW24-012 | HW-TB-034 |
| HW24-013 | HW-TB-037 |
| HW24-014 | HW-TB-036 |
| HW24-015 | HW-TB-039 |
| HW24-016 | HW-TB-040 |
| HW24-017 | HW-TB-043 |
| HW24-018 | HW-TB-041 |
| HW24-019 | HW-TB-052 |
| HW24-020 | HW-TB-045 |
| HW24-021 | HW-TB-053 |
| HW24-022 | HW-TB-024 |
| HW24-023 | HW-TB-059 |
| HW24-024 | HW-TB-106 |
| HW24-025 | HW-TB-111 |
| HW24-026 | HW-TB-084 |
| HW24-027 | HW-TB-088 |
| HW24-028 | HW-TB-014 |
| HW24-029 | HW-TB-089 |
| HW24-030 | HW-TB-110 |
| HW24-031 | HW-TB-125 |
| HW24-032 | HW-TB-126 |
| HW24-033 | HW-TB-127 |
| COORD-001 | HW-TB-079 |
| COORD-002 | HW-TB-115 |
| COORD-003 | HW-TB-021 |
| COORD-004 | HW-TB-073 |
| COORD-005 | HW-TB-024 |
| COORD-006 | HW-TB-042 |
| COORD-007 | HW-TB-126 |
| HW-SD-001 | HW-TB-082 |
| HW-SD-002 | HW-TB-082 |
| HW-SD-003 | HW-TB-082 |
| HW-SD-004 | HW-TB-082 |
| HW-SD-005 | HW-TB-082 |
| HW-SD-006 | HW-TB-083 |
| HW-SD-007 | HW-TB-083 |

## HW-TB-004 — Architecture decision records

Use `docs/design/adr/NNNN-title.md` for future decisions. Each record contains context, decision, alternatives, consequences, source refs, review status, owner role and reversal conditions. Link affected HW-TB IDs and record superseding decisions.

| Decision | Choice | Alternative and tradeoff | Reversal |
|---|---|---|---|
| ADR-001 | Retain SQLite queue and shared ledger | External broker adds operations and hosting cost | Migrate only after measured contention and tested state transfer |
| ADR-002 | Keep proposal generation separate from trusted verification | Provider self-certification has insufficient independence | Retain separate verifier in any replacement |
| ADR-003 | Keep self-development promotion local and deployment explicit | Automatic deployment couples candidate risk to service availability | Require separate release review and rollback evidence |

These are proposed design decisions reviewed against the current source boundaries. Operator approval remains necessary for deployment and any external access changes.

## HW-TB-005 — Versioned interfaces

Preserve existing wire formats until adapters and compatibility tests are designed. Proposed contract versions below describe required fields and ownership.

| Boundary | Required fields | Validation |
|---|---|---|
| Task to queue | task ID, revision, project, scope, dependencies, priority, suite, approval | Unique identity and valid DAG, approved scope only |
| Claim to runner | task ID, claim token, pinned commit, source hashes, attempt | Token and source match current durable record |
| Router to provider | attempt ID, eligible model, bounded context, reservation ID | Reservation precedes dispatch, free entitlement current |
| Proposal to verifier | task ID, nonce, path, before hash, replacement | Exact scope, byte limit and hash match |
| Verifier to promotion | status, executed, exit code, output SHA, suite identity, source SHA | Positive expected count, zero exit and no failures or skips |
| Promotion to log | attempt ID, parent, commit, evidence hashes, disposition | Expected ref updated and receipt matches |

Version changes require a reader compatibility test and migration plan. Unknown versions fail closed. Keep private payloads out of public result envelopes. Existing code uses different representations across lanes, so adapters must explicitly translate and reject missing fields.

## HW-TB-006 — Deployment modes

| Mode | Allowed | Denied |
|---|---|---|
| Synthetic development | Local synthetic fixtures and offline tests | Private checkout, real credentials, external calls |
| Public CI | Committed synthetic inputs and bounded tests | Private tasks, paid runners, secrets in artifacts |
| Local private | Approved scopes, isolated execution, attested free providers | Main writes, paid fallback, unapproved disclosure |
| Remote private | Same controls after explicit hosting and access review | Automatic account creation, unverified billing |
| Paused | Read-only diagnostics and safe recovery | New dispatch or promotion |

Mode changes are operator-controlled. Missing configuration defaults to paused admission. Existing service flags and distinct private credentials remain authoritative.

## HW-TB-007 — Threat model

| Risk | Control and owner | Acceptance test |
|---|---|---|
| Prompt or patch injection | Policy validates scope and trusted test identity | Reject attempts to modify tests, credentials or other paths |
| False PASS | Verifier checks execution evidence and independent rerun | Reject zero tests, skips, inconsistent exit and forged summaries |
| Secret disclosure | Host stores secrets privately, logs use redacted fields | Seed synthetic secret and check all exported outputs |
| Quota race | Ledger reserves atomically before network use | Concurrent requests cannot exceed configured ceilings |
| Stale promotion | Git lock and expected parent check | Concurrent edits to same file reject stale candidate |
| Sandbox escape | Host denies network and exposes read-only source | Probe network and host writes in isolated test |
| Duplicate delivery | Docs revision and Git expected-parent checks | Retry after ambiguous response yields one matching receipt |
| Corrupt storage | Host pauses admission, preserves ledger and backups | Simulate disk full and interrupted transaction |

Trusted components include host policy, verifier and operator configuration. Provider responses, document contents and candidate code are untrusted. Residual risk includes test-process tampering and host compromise. Use independent checks and least privilege, with security review before changing the trust boundary.

## HW-TB-008 — Release maturity

| Level | Evidence required | Allowed claim |
|---|---|---|
| Design reviewed | Specification, traceability and negative cases | Design ready for implementation review |
| Offline verified | Pinned source, actual executed tests and exit/hash receipts | Offline behavior verified for that snapshot |
| Host observed | Process identity, installed SHA and sandbox probe on target | Runtime observed on that host |
| Task verified | Real baseline, candidate and independent verification bound to commit | Scoped task verified |
| Endurance verified | 24h, 72h and seven-day observations with reconciliation | Only the observed period and configuration certified |

Any changed runtime, provider entitlement or source scope invalidates the corresponding evidence. Preserve failed attempts. A service heartbeat alone cannot certify inference, billing or task completion.
