# Hybrid AI Worker — Technical Design Backlog (HW-TB)

Version 1.1 · 2026-12-29 · 128 design tasks, 16 domains.

## Purpose and operating contract

This is the separate architectural design backlog for the Hybrid AI Worker itself, including its operating model, verification, installation and integrations. It defines what to specify and validate before implementation. The existing shared Log remains the source of execution status, Pending remains the assignment slot, and the reviewed self-development catalog remains an executable contract manifest. This file and `HW_DESIGN_BACKLOG.json` must not be fed to the runtime as tasks. Original IDs and historical results are retained. The plan is additive and does not authorize implementation, provider enrollment, installation, paid calls, private data publication, or main-branch changes.

**Goal:** durable autonomous multi-project work, bounded free-provider capacity, independent verification, safe Git delivery and operational observability. Continuous availability is separate from continuous inference. Remain safely idle when no capacity or eligible task exists.

## Architecture target

```mermaid
flowchart TD
  A[Shared Log and reviewed backlog] --> B[Task admission and durable queue]
  C[Pending and browser bridge] --> B
  B --> D[Policy and quota reservation]
  D --> E[Provider router or local execution]
  E --> F[Pinned sandbox and independent verifier]
  F --> G[Local feature promotion or approved private delivery]
  F --> H[Evidence and recovery]
  G --> H
  H --> A
```

Trust separation: the worker receives only approved scope, inference proposes a change, trusted tests execute outside candidate write authority, and promotion requires verified evidence and an expected ref. Secret storage and provider dashboards remain private. Public GitHub hosts public/synthetic material only.

## Pinned baseline and status caveats

| Ref | SHA | Scope |
|---|---|---|
| implementation/hw-direct-upgrade-20261229 | `8efa59924494fc3cdb9311d35afa05cb472d7439` | Planning base; direct upgrade/reconciliation design |
| implementation/hw-free-multi-expansion-20261229 | `cbdfadc1b0560341ecaec5c68c7432a1874decd5` | Multi-provider expansion |
| implementation/hw-persistent-scheduled-batches-20261229 | `b16f9eb965bf8d9b79413ac78eb0b3f1bc9bb639` | Persistent watches and scheduled batches |
| implementation/hw-self-development-catalog-expansion-20261229 | `eb57a9561216ef6141394e63d475303ce1e07975` | HW-SD-001–007 assignment catalog |
| implementation/autonomous-24x7 | `26dd0f9f15b9067041cbd268fa94abfd83f92ca9` | Legacy 33-task roadmap |
| fix/groq-curl-transport-20261229 | `b290da8e1a0ee88549b7acc07219291dd175d091` | Transport lineage |
| implementation/parallel-providers | `7c3f86e945a5fdfaae51f406a8884177ffc7fa32` | Earlier consolidated execution work |

Source inventory: `MASTER_DESIGN.md`, `DESIGN.md`, `INTEGRATION.md`, `HW24_BACKLOG.md`, `HYBRID_SELF_DEVELOPMENT.md`, `MULTI_MODEL_PLAN.md`, `FREE_PROVIDER_ONBOARDING.md`, `HW_FREE_MULTI_EXPANSION.md`, `HW_PERSISTENT_SCHEDULED_BATCH.md`, `HW_DIRECT_UPGRADE.md`. These describe different vintages; later reviewed policy supersedes earlier conflicting estimates, subject to independently verified account limits. Public GitHub commits and offline tests do not establish deployment, live inference, billing, or uptime. The earlier full-suite failures and withdrawn certifications must remain visible. Legacy assignments are mapped, not marked complete. The Log must be consulted for live status before any implementation assignment.

## Design workflow and acceptance

- P0: foundational or certification-critical. P1: required operational capability. P2: extensibility/operator experience. Priorities never override prerequisites.
- READY_TO_DESIGN: prerequisites empty. PLANNED: pending predecessor design review. Future design states: IN_DESIGN, IN_REVIEW, DESIGN_APPROVED, SUPERSEDED. Use BLOCKED with an explicit reason when required evidence is absent. Implementation and runtime certification are recorded separately.
- Each row requires a reviewed specification or ADR, explicit interface and failure cases, security and cost constraints as applicable, test plan (positive and negative), and traceability to current source. A design review is not an implementation PASS. Each implementation candidate is separately scoped, approved and independently verified.
- Start with HW-TB-001, then HW-TB-002 and HW-TB-003. The dependency graph enables concurrent design work when reviews are complete. Do not start implementation merely because a design record exists.
- Keep this plan versioned on its own design branch. Changes to live assignment manifests follow their existing independent review process. Publish only public-safe design artifacts.

## Backlog by domain

### 1. Architecture and governance (P0)

Reference files: `MASTER_DESIGN.md`, `DESIGN.md`, `INTEGRATION.md`, `HW24_BACKLOG.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-001 | Define system boundary | None | Context diagram and responsibilities for orchestrator, Docs, providers, execution, Git and host | — |
| HW-TB-002 | Inventory public branch topology | HW-TB-001 | Pinned branch matrix, ancestry and file-level divergence; identify consolidation candidate without merging | HW24-001 |
| HW-TB-003 | Map legacy backlog | HW-TB-002 | Map every HW24, COORD and HW-SD ID to design work; preserve original IDs and histories | — |
| HW-TB-004 | Define design decision records | HW-TB-001 | ADR template with options, constraints, owner, evidence and reversal plan | — |
| HW-TB-005 | Define versioned module interfaces | HW-TB-001, HW-TB-004 | Typed inputs/outputs and compatibility rules for queue, provider, verifier and delivery | — |
| HW-TB-006 | Specify deployment modes | HW-TB-001, HW-TB-005 | Define development, synthetic CI, local private, remote private and paused modes with allowed operations | — |
| HW-TB-007 | Define threat model | HW-TB-001, HW-TB-006 | Trust boundaries, assets, attacker capabilities, failure scenarios and control owners | — |
| HW-TB-008 | Define release maturity model | HW-TB-003, HW-TB-007 | Milestones with evidence gates and explicit offline versus runtime distinction | — |

### 2. Runtime convergence and installation (P0)

Reference files: `HW_DIRECT_UPGRADE.md`, `HW_FREE_MULTI_EXPANSION.md`, `upgrade_direct.py`, `orchestrator_service.py`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-009 | Reconcile direct runtime lineage | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007 | Compare direct upgrade, free expansion and scheduled branch trees, including Groq transport and self changes | — |
| HW-TB-010 | Specify runtime identity evidence | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007, HW-TB-009 | Process executable, working directory, pinned SHA, config schema and redacted service identity receipt | — |
| HW-TB-011 | Design safe preflight | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007, HW-TB-010 | Check idle queues, disk health, owner permissions, required sandbox, dependency versions and backup readiness | — |
| HW-TB-012 | Design migration ledger | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007, HW-TB-011 | Versioned SQLite/config migrations with monotonic accounting, idempotency and dry-run diff | — |
| HW-TB-013 | Specify upgrade transaction | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007, HW-TB-012 | Stage, stop, reconcile, switch, startup verification and safe rollback matrix | — |
| HW-TB-014 | Design rollback decision tree | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007, HW-TB-013 | Distinguish safe rollback from state-divergence stop; never erase new reservations or Git heads | HW24-028 |
| HW-TB-015 | Design host portability | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007 | WSL/Linux service adapters, Android Termux feasibility assessment and unsupported capabilities matrix | — |
| HW-TB-016 | Design reproducible install | HW-TB-001, HW-TB-002, HW-TB-006, HW-TB-007, HW-TB-013, HW-TB-015 | Pinned dependencies and offline checks; installer receipt plus recovery instructions | — |

### 3. Task model and backlog coordination (P0)

Reference files: `backlog.py`, `self_queue.py`, `task_router.py`, `scheduled_doc.py`, `HW24_BACKLOG.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-017 | Canonical task envelope | HW-TB-001, HW-TB-003, HW-TB-005 | Schema for task ID, revision, project, scope, dependencies, priority, budget, approvals and evidence | — |
| HW-TB-018 | Canonical state machine | HW-TB-001, HW-TB-003, HW-TB-005, HW-TB-017 | Transition table for proposed, approved, ready, leased, deferred, failed, verified and delivered | — |
| HW-TB-019 | Separate planning and execution manifests | HW-TB-001, HW-TB-003, HW-TB-005, HW-TB-017, HW-TB-018 | Design backlog maps to existing executable catalogs only through review; no automatic admission | — |
| HW-TB-020 | Dependency DAG | HW-TB-001, HW-TB-003, HW-TB-005, HW-TB-017 | Cycle detection, missing prerequisites, deterministic readiness and stable ordering | — |
| HW-TB-021 | Atomic task claims | HW-TB-001, HW-TB-003, HW-TB-005, HW-TB-018, HW-TB-020 | Lease ownership, fencing token, expiry and compare-and-swap semantics | HW24-008, COORD-003 |
| HW-TB-022 | Idempotent task and attempt identities | HW-TB-001, HW-TB-003, HW-TB-005, HW-TB-021 | Deduplicate across restarts, revisions, providers and external receipt delivery | — |
| HW-TB-023 | Cross-AI coordination | HW-TB-001, HW-TB-003, HW-TB-005, HW-TB-018, HW-TB-022 | Shared Log events and Pending single-slot semantics; reconciliation of competing agents | — |
| HW-TB-024 | Scheduler fairness and priorities | HW-TB-001, HW-TB-003, HW-TB-005, HW-TB-020, HW-TB-021, HW-TB-023 | Risk-aware eligibility, bounded starvation, project fairness and deterministic tie-breaks | HW24-022, COORD-005 |

### 4. Budget, entitlement and accounting (P0)

Reference files: `shared_budget.py`, `unified_budget.py`, `free_ai_registry.py`, `HW_DIRECT_UPGRADE.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-025 | Authoritative quota policy | HW-TB-005, HW-TB-007, HW-TB-009 | Define global 450/day, 15/min, 250k tokens/min as ceilings and lower account overrides | — |
| HW-TB-026 | Quota reservation transaction | HW-TB-005, HW-TB-007, HW-TB-009, HW-TB-025 | Atomic global/account/group/model/unit checks with concurrency and no refund after dispatch | HW24-003 |
| HW-TB-027 | Rolling windows and UTC day | HW-TB-005, HW-TB-007, HW-TB-009, HW-TB-025 | Specify time arithmetic, clock skew and reset behavior for daily and rolling limits | — |
| HW-TB-028 | Shared upstream groups | HW-TB-005, HW-TB-007, HW-TB-009, HW-TB-025 | Explicit group mapping, unknown provider denial and account alias collision tests | HW24-005 |
| HW-TB-029 | Legacy reconciliation | HW-TB-005, HW-TB-007, HW-TB-009, HW-TB-026, HW-TB-027, HW-TB-028 | Import old ledgers exactly once, conservative unknown usage, conflicting groups stop | — |
| HW-TB-030 | Entitlement lifecycle | HW-TB-005, HW-TB-007, HW-TB-009, HW-TB-025, HW-TB-028 | Evidence for free tier, billing disabled, permitted use, expiry, revocation and no paid fallback | HW24-002, HW24-004 |
| HW-TB-031 | Budget prediction | HW-TB-005, HW-TB-007, HW-TB-009, HW-TB-025, HW-TB-030 | Worst-case input/output/units bounds and per-task attempt ceilings before admission | — |
| HW-TB-032 | Accounting invariants | HW-TB-005, HW-TB-007, HW-TB-009, HW-TB-026, HW-TB-027, HW-TB-029, HW-TB-030, HW-TB-031 | Reconciliation audit format, duplicate detection, process crash, DB full and multi-process invariants | — |

### 5. Providers and model adapters (P1)

Reference files: `multi_models.py`, `cloudflare_policy.py`, `FREE_PROVIDER_ONBOARDING.md`, `MULTI_MODEL_PLAN.md`, `groq_transport.py`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-033 | Provider capability registry | HW-TB-005, HW-TB-029, HW-TB-030 | Normalized model records, text/tool support, context length, source dates and eligibility separate from discovery | — |
| HW-TB-034 | Gemini direct adapter | HW-TB-005, HW-TB-029, HW-TB-030, HW-TB-033 | Transport contract, bounded outputs, authentication and shared limits; distinguish subscription and API access | HW24-012 |
| HW-TB-035 | Groq adapter parity | HW-TB-005, HW-TB-029, HW-TB-030, HW-TB-033 | Verify curl and HTTP behavior, timeouts, redirects, SSE/JSON parsing and rate headers | — |
| HW-TB-036 | OpenRouter free-only adapter | HW-TB-005, HW-TB-029, HW-TB-030, HW-TB-033 | Specify zero-price model allowlist, maximum price controls, disabled paid fallback and response validation | HW24-014 |
| HW-TB-037 | Cloudflare units adapter | HW-TB-005, HW-TB-029, HW-TB-030, HW-TB-031, HW-TB-033 | Reviewed rate table, unit bound plus safety margin, quarantine unknown rates and conservative local cap | HW24-013 |
| HW-TB-038 | NVIDIA and Cohere policy | HW-TB-005, HW-TB-029, HW-TB-030, HW-TB-033 | Distinguish development/trial rights and production eligibility with account-specific gating | — |
| HW-TB-039 | Local Ollama adapter | HW-TB-005, HW-TB-029, HW-TB-030, HW-TB-033 | Loopback-only endpoint, model digest, cloud disabled, installed model and host resource caps | HW24-015 |
| HW-TB-040 | Candidate provider assessment | HW-TB-005, HW-TB-029, HW-TB-030, HW-TB-033 | Review remaining registry candidates with terms, license, quota, maintenance and adapter decision matrix | HW24-016 |

### 6. Routing and resource management (P1)

Reference files: `multi_models.py`, `task_router.py`, `provider_dispatch.py`, `HW_FREE_MULTI_EXPANSION.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-041 | Capability-aware routing | HW-TB-025, HW-TB-033, HW-TB-040 | Deterministic filter by task type, context, entitlement, health and resource needs | HW24-018 |
| HW-TB-042 | Model quality profiles | HW-TB-025, HW-TB-033, HW-TB-040, HW-TB-041 | Calibrate model suitability from held-out task classes and observed verified receipts | COORD-006 |
| HW-TB-043 | Retry and cooldown policy | HW-TB-025, HW-TB-033, HW-TB-040, HW-TB-041 | Bound attempts, model/provider classifications, jitter and durable backoff | HW24-017 |
| HW-TB-044 | Failover by upstream independence | HW-TB-025, HW-TB-033, HW-TB-040, HW-TB-041, HW-TB-043 | Prefer distinct account groups without duplicating reservations or bypassing limits | — |
| HW-TB-045 | Context budget and compression | HW-TB-025, HW-TB-033, HW-TB-040, HW-TB-041 | Token cap, relevant pinned files only, redaction and reproducible context hash | HW24-020 |
| HW-TB-046 | Concurrency admission | HW-TB-021, HW-TB-024, HW-TB-025, HW-TB-033, HW-TB-040, HW-TB-041 | Independent paths and per-lane slots, host capacity, lock ordering and conflict rules | — |
| HW-TB-047 | Resource telemetry | HW-TB-025, HW-TB-033, HW-TB-040, HW-TB-046 | CPU, memory, disk, wall time and execution slot limits with safe pause thresholds | — |
| HW-TB-048 | Graceful capacity exhaustion | HW-TB-025, HW-TB-033, HW-TB-040, HW-TB-043, HW-TB-046, HW-TB-047 | Durable wait reasons and next eligible time; no busy loops or paid escalation | — |

### 7. Execution and sandbox (P0)

Reference files: `task_policy.py`, `runner.py`, `self_verifier.py`, `pinned_inventory.py`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-049 | Pinned source inventory | HW-TB-007, HW-TB-017, HW-TB-021 | Track regular files, path scope, hashes and immutable source snapshot | — |
| HW-TB-050 | Patch format contract | HW-TB-007, HW-TB-017, HW-TB-021, HW-TB-049 | Reject malformed operations, stale hashes, invalid paths, symlinks, no-op or oversized edits | — |
| HW-TB-051 | Sandbox boundary | HW-TB-007, HW-TB-017, HW-TB-021, HW-TB-049 | No network, read-only host/source, minimal env, writable temp, resource limits and isolation probe | — |
| HW-TB-052 | Task decomposition rules | HW-TB-007, HW-TB-017, HW-TB-021, HW-TB-050 | Split multi-file and high-risk work into independently verifiable scoped changes | HW24-019 |
| HW-TB-053 | Deterministic execution environment | HW-TB-007, HW-TB-017, HW-TB-021, HW-TB-049, HW-TB-051 | Pin interpreter, dependencies, seeds, working directory and timeout | HW24-021 |
| HW-TB-054 | Execution receipts | HW-TB-007, HW-TB-017, HW-TB-021, HW-TB-053 | Record command identifier, status, executed tests, exit code, output hash and provenance | — |
| HW-TB-055 | Crash checkpoints | HW-TB-007, HW-TB-017, HW-TB-021, HW-TB-054 | Define recovery at baseline, inference, candidate, verification and promotion boundaries | HW24-009 |
| HW-TB-056 | Quarantine unsafe work | HW-TB-007, HW-TB-017, HW-TB-021, HW-TB-050, HW-TB-051, HW-TB-055 | Disable execution on scope violation, uncertain process or sandbox failure; preserve evidence | — |

### 8. Independent verification and evidence (P0)

Reference files: `quality_gate.py`, `self_verifier.py`, `cp_runner.py`, `MASTER_DESIGN.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-057 | Trusted baseline contract | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054 | Require nominated failure with exact executed count and validated runner identity | — |
| HW-TB-058 | Candidate acceptance contract | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054, HW-TB-057 | Require exact positive executed count, zero exit, no failures/errors/skips and scope parity | — |
| HW-TB-059 | Verifier independence | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054, HW-TB-057, HW-TB-058 | Trusted tests and harness outside candidate write scope; separate execution and immutable inputs | HW24-023 |
| HW-TB-060 | Adversarial false PASS resistance | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054, HW-TB-059 | Detect forged summaries, test tampering, zero tests and unexpected baseline errors | — |
| HW-TB-061 | Regression compatibility | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054, HW-TB-058, HW-TB-059 | Matrix legacy and new suites, separate platform failures and genuine regressions | — |
| HW-TB-062 | Mutation and negative controls | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054, HW-TB-059, HW-TB-060 | Prove core gates fail when controls are intentionally violated | — |
| HW-TB-063 | Evidence schema and integrity | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054, HW-TB-057, HW-TB-058, HW-TB-059 | Bind baseline/candidate/extra outputs, source SHA, parent, commit and attempt to a receipt | — |
| HW-TB-064 | Certification levels | HW-TB-049, HW-TB-050, HW-TB-051, HW-TB-054, HW-TB-060, HW-TB-061, HW-TB-062, HW-TB-063 | Define document assertion, offline verified, real runtime reported, independently verified and endurance | — |

### 9. Git delivery and promotion (P0)

Reference files: `github_write.py`, `self_promotion.py`, `delivery_transaction.py`, `INTEGRATION.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-065 | Git least privilege | HW-TB-018, HW-TB-049, HW-TB-059, HW-TB-063 | Read and write credentials separated; explicit project/ref allowlist, no main writes | — |
| HW-TB-066 | Commit construction | HW-TB-018, HW-TB-049, HW-TB-059, HW-TB-063, HW-TB-065 | Single-target diffs, source/tree binding and deterministic message conventions | — |
| HW-TB-067 | Ref promotion CAS | HW-TB-018, HW-TB-049, HW-TB-059, HW-TB-063, HW-TB-066 | Serialize local promotion with expected parent and conflict detection | — |
| HW-TB-068 | Rebase eligibility | HW-TB-018, HW-TB-049, HW-TB-059, HW-TB-063, HW-TB-067 | Permit only unchanged target/test inputs and rerun verification after parent drift | — |
| HW-TB-069 | Private delivery transaction | HW-TB-018, HW-TB-023, HW-TB-049, HW-TB-059, HW-TB-063, HW-TB-067 | Atomic intent, expected remote ref, idempotent retry and receipt verification | HW24-011 |
| HW-TB-070 | Public/private separation | HW-TB-007, HW-TB-018, HW-TB-049, HW-TB-059, HW-TB-063, HW-TB-065 | No private source, paths, prompts, credentials, artifacts or task metadata in public repo/CI | — |
| HW-TB-071 | Rollback and audit trail | HW-TB-018, HW-TB-049, HW-TB-059, HW-TB-063, HW-TB-067, HW-TB-069 | Revert by approved commit; preserve history and verified receipts | — |
| HW-TB-072 | Release separation | HW-TB-018, HW-TB-049, HW-TB-059, HW-TB-063, HW-TB-064, HW-TB-067, HW-TB-071 | Local feature PASS never deploys runtime automatically; gated installation and version identity | — |

### 10. Google Docs and browser bridge (P1)

Reference files: `google_docs_adapter.py`, `oauth_transport.py`, `scheduled_batch.py`, `browser_bridge/`, `HW_PERSISTENT_SCHEDULED_BATCH.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-073 | Log event schema | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054 | Append-only markers, revisions, deduplication and compact redacted public status | COORD-004 |
| HW-TB-074 | Pending slot state machine | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054, HW-TB-073 | Exactly one matching task, nonce and revision; conflicts pause without clearing | — |
| HW-TB-075 | Docs API resilience | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054, HW-TB-073, HW-TB-074 | 429, 5xx, revision conflict and ambiguous writes with readback before retries | — |
| HW-TB-076 | OAuth and private mailbox | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054, HW-TB-075 | Least privilege, local secret custody, expiry and durable deduplication | — |
| HW-TB-077 | Browser watch manifest | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054, HW-TB-074 | Explicitly armed URLs, unique tab rebind, alarm scheduling and round-robin cap | — |
| HW-TB-078 | Browser receipt lifecycle | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054, HW-TB-077 | Persistent identity/hash, interrupted download recovery, capacity limit and duplicate protection | — |
| HW-TB-079 | Scheduled batch contract | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054, HW-TB-074, HW-TB-078 | Validate up to configured limit, tracked files, dependencies and independent pinned-snapshot edits | COORD-001 |
| HW-TB-080 | Native scheduling boundary | HW-TB-019, HW-TB-022, HW-TB-023, HW-TB-054, HW-TB-077, HW-TB-079 | Document actual cloud actions versus local tasks and watches; verify actual native run receipt | — |

### 11. Autonomous self-development (P1)

Reference files: `self_development.py`, `self_development.json`, `self_queue.py`, `HYBRID_SELF_DEVELOPMENT.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-081 | Catalog governance | HW-TB-019, HW-TB-024, HW-TB-057, HW-TB-058, HW-TB-065, HW-TB-067 | Append-only validated IDs, allowed targets, immutable prior tests and ancestry checks | — |
| HW-TB-082 | Seed evidence reconciliation | HW-TB-019, HW-TB-024, HW-TB-057, HW-TB-058, HW-TB-063, HW-TB-065, HW-TB-067, HW-TB-081 | Reconcile SD001 through SD005 process-reported local commits against actual feature ref | HW-SD-001, HW-SD-002, HW-SD-003, HW-SD-004, HW-SD-005 |
| HW-TB-083 | Complete SD006/007 gate | HW-TB-019, HW-TB-024, HW-TB-057, HW-TB-058, HW-TB-065, HW-TB-067, HW-TB-082 | Confirm real contracts with baseline/candidate evidence and parent/ref consistency | HW-SD-006, HW-SD-007 |
| HW-TB-084 | Catalog replenishment protocol | HW-TB-019, HW-TB-024, HW-TB-057, HW-TB-058, HW-TB-065, HW-TB-067, HW-TB-081, HW-TB-083 | At most two reviewed tasks after preceding verified PASS; baseline fail and fixture pass before append | HW24-026 |
| HW-TB-085 | Parallel self-development | HW-TB-019, HW-TB-024, HW-TB-046, HW-TB-057, HW-TB-058, HW-TB-065, HW-TB-067, HW-TB-081 | Independent target locks and dependency constraints, two slots only where proven safe | — |
| HW-TB-086 | Failure repair procedure | HW-TB-019, HW-TB-024, HW-TB-055, HW-TB-057, HW-TB-058, HW-TB-065, HW-TB-067, HW-TB-082, HW-TB-083 | Retain historical FAIL, bounded retry with new attempt ID, quarantine uncertain result | — |
| HW-TB-087 | Promotion regression | HW-TB-019, HW-TB-024, HW-TB-057, HW-TB-058, HW-TB-059, HW-TB-065, HW-TB-067, HW-TB-068, HW-TB-085 | Check local ref and trusted tests after concurrent promotion; test parent drift | — |
| HW-TB-088 | Self-improvement maturity | HW-TB-019, HW-TB-024, HW-TB-042, HW-TB-057, HW-TB-058, HW-TB-065, HW-TB-067, HW-TB-084, HW-TB-086, HW-TB-087 | Holdout metrics, rollback and explicit approval for deployment; no modification of trust root by worker | HW24-027 |

### 12. Security, privacy and approval (P0)

Reference files: `DESIGN.md`, `INTEGRATION.md`, `oauth_transport.py`, `task_policy.py`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-089 | Secret storage contract | HW-TB-007, HW-TB-030, HW-TB-051, HW-TB-065 | Private directory, owner permissions, no echo, rotation and redacted diagnostics | HW24-029 |
| HW-TB-090 | Network egress policy | HW-TB-007, HW-TB-030, HW-TB-051, HW-TB-065, HW-TB-089 | Endpoint allowlists, TLS, redirects denied, no browser token theft or private payload exfiltration | — |
| HW-TB-091 | Project authorization model | HW-TB-007, HW-TB-030, HW-TB-051, HW-TB-065, HW-TB-089 | Project isolation, scope approval, data sensitivity and separate credentials | — |
| HW-TB-092 | Prompt and proposal trust | HW-TB-007, HW-TB-030, HW-TB-050, HW-TB-051, HW-TB-065, HW-TB-091 | Treat external text as untrusted; schema validation and approved scope before execution | — |
| HW-TB-093 | Sensitive log sanitizer | HW-TB-007, HW-TB-030, HW-TB-051, HW-TB-065, HW-TB-073, HW-TB-089 | Redact secret-shaped strings, local paths and private identifiers before external publication | — |
| HW-TB-094 | Emergency stop and resume | HW-TB-007, HW-TB-021, HW-TB-030, HW-TB-051, HW-TB-065, HW-TB-091 | Stop new admission, drain or quarantine in-flight work, authorized recovery | — |
| HW-TB-095 | Supply-chain controls | HW-TB-007, HW-TB-030, HW-TB-051, HW-TB-053, HW-TB-065, HW-TB-089 | Pinned dependencies, license inventory, provenance and vulnerability triage | — |
| HW-TB-096 | Security verification matrix | HW-TB-007, HW-TB-030, HW-TB-051, HW-TB-065, HW-TB-089, HW-TB-090, HW-TB-091, HW-TB-092, HW-TB-093, HW-TB-094, HW-TB-095 | Adversarial tests for traversal, symlink, secret leakage, cross-project and unauthorized ref writes | — |

### 13. Operations and hosting (P1)

Reference files: `service_setup.py`, `upgrade_direct.py`, `HW24_BACKLOG.md`, `HW_DIRECT_UPGRADE.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-097 | Hosting decision matrix | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-031, HW-TB-051, HW-TB-094 | Compare local WSL, Linux VM, Android and bounded CI for uptime, disk, isolation and real zero-spend controls | — |
| HW-TB-098 | Service lifecycle | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-031, HW-TB-051, HW-TB-094, HW-TB-097 | Autostart, restart policy, watchdog, shutdown and process identity checks | HW24-006 |
| HW-TB-099 | Durable storage | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-029, HW-TB-031, HW-TB-051, HW-TB-094, HW-TB-098 | WAL, fsync, backup frequency, retention, recovery point and integrity check | HW24-007 |
| HW-TB-100 | Disaster recovery drill | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-031, HW-TB-051, HW-TB-067, HW-TB-094, HW-TB-099 | Restore into isolated host, reconcile queue and quota, detect stale feature refs | — |
| HW-TB-101 | Network and power interruption | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-031, HW-TB-051, HW-TB-094, HW-TB-098, HW-TB-099, HW-TB-100 | Offline pause, reconnection, sleep/reboot handling and no duplicate external actions | — |
| HW-TB-102 | Deployment monitoring | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-031, HW-TB-051, HW-TB-054, HW-TB-094, HW-TB-098 | Heartbeat freshness, actual runtime SHA, queue progress and provider eligibility | — |
| HW-TB-103 | Operational incident runbook | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-031, HW-TB-051, HW-TB-094, HW-TB-100, HW-TB-101, HW-TB-102 | Triage storage, sandbox, auth, quota, Git divergence and Docs conflicts | — |
| HW-TB-104 | Host acceptance gate | HW-TB-010, HW-TB-011, HW-TB-013, HW-TB-031, HW-TB-051, HW-TB-094, HW-TB-097, HW-TB-098, HW-TB-100, HW-TB-101, HW-TB-103 | Actual service and sandbox probe plus no-charge bounded task evidence and restart recovery | HW24-010 |

### 14. Observability and operator UI (P2)

Reference files: `orchestrator_service.py`, `multi_models.py`, `HW_FREE_MULTI_EXPANSION.md`, `browser_bridge/`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-105 | Unified status contract | HW-TB-018, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-102 | Schema for runtime, current stage, queue counts, blocked causes and last verified result | — |
| HW-TB-106 | Provider health dashboard | HW-TB-018, HW-TB-042, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-102, HW-TB-105 | Eligible versus successful inference, cooldown, quota remaining and evidence freshness | HW24-024 |
| HW-TB-107 | Task timeline view | HW-TB-018, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-102, HW-TB-105 | Attempts, parent dependencies, expected failures, hashes and certified delivery | — |
| HW-TB-108 | Budget and cost dashboard | HW-TB-018, HW-TB-032, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-102, HW-TB-105 | Show reserved attempts and units against global/account caps, unknown cost stays unknown | — |
| HW-TB-109 | Operator actions | HW-TB-018, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-094, HW-TB-102, HW-TB-105 | Pause/resume, review failure, rotate keys locally, approve catalog and emergency stop | — |
| HW-TB-110 | Alerts and escalation policy | HW-TB-018, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-102, HW-TB-105, HW-TB-107, HW-TB-109 | Only meaningful changes or stale evidence; deduplicate by marker and severity | HW24-030 |
| HW-TB-111 | Diagnostic export | HW-TB-018, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-093, HW-TB-102, HW-TB-105 | Redacted status bundle with schema version, source commit and hashes | HW24-025 |
| HW-TB-112 | UX acceptance | HW-TB-018, HW-TB-054, HW-TB-063, HW-TB-073, HW-TB-102, HW-TB-106, HW-TB-107, HW-TB-108, HW-TB-109, HW-TB-110, HW-TB-111 | Accessible mobile/desktop views, clear unavailable states and no false green on stale heartbeat | — |

### 15. Multi-project and extensibility (P2)

Reference files: `cp_service.py`, `generic_executor.py`, `private_backlog.py`, `HW-036-POLICY.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-113 | Project adapter interface | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-070, HW-TB-091 | Define inventory, test command selection, scope authority and evidence per project | — |
| HW-TB-114 | QA Workstation adapter design | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-070, HW-TB-091, HW-TB-113 | Map CP/HW37 workflows and existing runner constraints without private project data | — |
| HW-TB-115 | Generic repository adapter | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-070, HW-TB-091, HW-TB-113 | Support approved Python/Node tasks using pinned checkout and trusted contracts | COORD-002 |
| HW-TB-116 | Multi-project isolation | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-070, HW-TB-091, HW-TB-113 | Per-project queue, worktree, config, credential and log access boundaries | — |
| HW-TB-117 | Portfolio task prioritization | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-070, HW-TB-091, HW-TB-113, HW-TB-116 | Allocate bounded capacity by priority, deadlines and expected verified value | — |
| HW-TB-118 | Reusable capability catalog | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-064, HW-TB-070, HW-TB-091, HW-TB-113 | Versioned skills with source, test evidence, licensing and promotion criteria | — |
| HW-TB-119 | Knowledge and context reuse | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-070, HW-TB-091, HW-TB-118 | Content-addressed public-safe knowledge, provenance, expiry and no cross-tenant leakage | — |
| HW-TB-120 | External integration review | HW-TB-017, HW-TB-024, HW-TB-041, HW-TB-049, HW-TB-070, HW-TB-091, HW-TB-114, HW-TB-115, HW-TB-116, HW-TB-117, HW-TB-118, HW-TB-119 | Define adapter conformance suite for future AI tools, webhooks and APIs | — |

### 16. Certification and staged rollout (P0)

Reference files: `MASTER_DESIGN.md`, `HW24_BACKLOG.md`, `HW_PERSISTENT_SCHEDULED_BATCH.md`, `HW_DIRECT_UPGRADE.md`.

| ID | Design task | Prerequisites | Required design artifact / acceptance scope | Existing IDs |
|---|---|---|---|---|
| HW-TB-121 | Complete offline regression matrix | HW-TB-008, HW-TB-064, HW-TB-096, HW-TB-104 | Execute pinned parent and target suites, capture exit/test counts and failure names | — |
| HW-TB-122 | Real WSL acceptance | HW-TB-008, HW-TB-013, HW-TB-051, HW-TB-064, HW-TB-083, HW-TB-096, HW-TB-104, HW-TB-121 | Confirm direct runtime installed, exact process SHA, actual sandbox and valid configuration | — |
| HW-TB-123 | Provider smoke evidence | HW-TB-008, HW-TB-030, HW-TB-034, HW-TB-035, HW-TB-036, HW-TB-037, HW-TB-038, HW-TB-039, HW-TB-064, HW-TB-096, HW-TB-104, HW-TB-122 | For individually attested free models, record actual bounded inference and quota delta | — |
| HW-TB-124 | Scheduled end-to-end gate | HW-TB-008, HW-TB-064, HW-TB-079, HW-TB-080, HW-TB-096, HW-TB-104, HW-TB-122 | Observe a real approved native run, matching Pending/receipt, sandbox and Log, without claiming bulk cloud tasks | — |
| HW-TB-125 | 24-hour endurance | HW-TB-008, HW-TB-064, HW-TB-096, HW-TB-101, HW-TB-104, HW-TB-122, HW-TB-123, HW-TB-124 | Verify restarts, queue progress, no duplicate dispatch and no cost or quota violation | HW24-031 |
| HW-TB-126 | 72-hour unattended gate | HW-TB-008, HW-TB-064, HW-TB-096, HW-TB-104, HW-TB-125 | Repeat with transient disruptions and durable recovery, report all failures | HW24-032, COORD-007 |
| HW-TB-127 | Seven-day zero-spend gate | HW-TB-008, HW-TB-032, HW-TB-064, HW-TB-096, HW-TB-104, HW-TB-126 | Reconcile real account billing evidence with local reservations and verified task throughput | HW24-033 |
| HW-TB-128 | Release readiness decision | HW-TB-008, HW-TB-064, HW-TB-072, HW-TB-088, HW-TB-096, HW-TB-104, HW-TB-112, HW-TB-120, HW-TB-127 | Publish scoped certification, known limitations, rollback pointer and approved next backlog tasks | — |

## Release gates

| Gate | Mandatory outcome | Design tasks |
|---|---|---|
| G0 Architecture | Reviewed interfaces, convergence plan, trust boundaries and state model | HW-TB-001–024 |
| G1 Safe execution | Atomic accounting, provider eligibility, sandbox, verifier, safe promotion and security design | HW-TB-025–072, 089–096 |
| G2 Autonomous operation | Docs/extension, reviewed catalog, runtime operations and recovery | HW-TB-073–088, 097–104 |
| G3 Operator and project readiness | Observable operation, project isolation, reusable adapters | HW-TB-105–120 |
| G4 Certified rollout | Offline matrix, actual runtime, real eligible inference and scheduled result, 24h/72h/7-day endurance | HW-TB-121–128 |

Gates refer to design coverage. Actual gate certification requires execution receipts and a separate reviewed implementation. No numeric completion percentage is inferred from planned work.

## Legacy crosswalk

| Original ID | Design task |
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

## Non-negotiable invariants

- No paid fallback, no exceeding shared or stricter provider/account limits, fail closed on missing attestations; local electricity and host costs are external.
- No main writes, no automatic promotion of deployed runtime, no private data in public GitHub or public CI.
- No false PASS: verify executed count, exit code, output SHA-256, pinned source and commit/ref; preserve failed attempts.
- Separate native scheduled actions, explicitly armed browser watches and local scheduled task manifest. Do not claim cloud tasks from local manifest length.
- Cloud hosting requires independently verified free entitlement and isolation; no unapproved accounts, paid infrastructure or billing activation.
- Deployment and live execution remain unverified until actual runtime identity and appropriate receipts are observed.

## Design progress

All 128 specifications have been authored and checked against the pinned source boundaries. Status DESIGN_APPROVED denotes author design review only. Independent review, implementation and runtime certification remain separate. The JSON tracks each artifact. The branch inventory records the observed GitHub comparisons.

| Design tasks | Artifact |
|---|---|
| HW-TB-001–008 | [ARCHITECTURE](docs/design/ARCHITECTURE.md) |
| HW-TB-009–016 | [RUNTIME](docs/design/RUNTIME.md) |
| HW-TB-017–024 | [QUEUE](docs/design/QUEUE.md) |
| HW-TB-025–032 | [BUDGET](docs/design/BUDGET.md) |
| HW-TB-033–040 | [PROVIDERS](docs/design/PROVIDERS.md) |
| HW-TB-041–056 | [EXECUTION](docs/design/EXECUTION.md) |
| HW-TB-057–072 | [VERIFICATION](docs/design/VERIFICATION.md) |
| HW-TB-073–088 | [DOCS_SELF](docs/design/DOCS_SELF.md) |
| HW-TB-089–104 | [SECURITY_OPERATIONS](docs/design/SECURITY_OPERATIONS.md) |
| HW-TB-105–128 | [ROLLOUT](docs/design/ROLLOUT.md) |
| HW-TB-002 | [Branch inventory](docs/design/BRANCH_INVENTORY.md) |

Next implementation review starts with trust separation in HW-TB-059 and quota reconciliation in HW-TB-029. Select a scoped implementation task after review of its prerequisites. No task has been added to the executable catalog by this design update.
