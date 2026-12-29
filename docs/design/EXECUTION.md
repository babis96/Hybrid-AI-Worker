# Routing, capacity and execution

Scope HW-TB-041–056. All routing decisions must be reproducible from a redacted policy snapshot. Proposed controls require implementation and tests before release.

## HW-TB-041 — Capability routing

Filter candidates by approved task kind, context size, transport support, current entitlement, cooldown and quota. Rank the remaining models using observed quality and stable task-specific tie breaking. Record rejection reasons without prompt content. An empty set produces a durable deferred result.

## HW-TB-042 — Quality profiles

Maintain counts by model, task class and verifier version. Use independent candidate results and held-out examples. Track sample size and uncertainty. Avoid treating catalog discovery or syntactic patch validity as task success. Reset or separate profiles when verifier contracts change.

## HW-TB-043 — Retry policy

Bound inference attempts per task. Distinguish invalid patch, rate limit, authentication, billing and transient network failures. Persist cooldown and next eligible time. Honor retry hints within conservative bounds. An uncertain dispatch retains its reservation and requires reconciliation.

## HW-TB-044 — Independent failover

Prefer distinct verified upstream account groups. Reserve each attempt before sending. A second model on the same account shares its quota. Stop when all eligible groups are exhausted. Test repeated failure with aliases of the same upstream.

## HW-TB-045 — Context

Select only approved pinned files and relevant task instructions. Redact secrets and unrelated private data before external transmission. Record source and context hashes locally. Bound input bytes and estimated tokens. Refuse oversize context or split the task without broadening scope.

## HW-TB-046 — Concurrency

Use bounded lane slots and per-project path conflict checks. Acquire queue claims before execution and serialize ref promotion with a Git lock. Revalidate parent and target blobs under the lock. Reject overlapping writes and stale claims. Test two independent paths and two conflicting paths.

## HW-TB-047 — Host resources

Measure available disk, memory, CPU time and elapsed execution time. Configure limits before admission and enforce process limits during execution. Pause new work below disk headroom or when isolation cannot be created. Preserve failure receipts and alert on persistent storage pressure.

## HW-TB-048 — Capacity waits

Persist a reason and earliest retry time for unavailable providers, quota windows and busy lanes. Use bounded backoff and jitter. Wake on a relevant state change or expiry. Do not retry malformed tasks automatically. Test restart while waiting and no busy loop.

## HW-TB-049 — Source inventory

Resolve an approved commit and enumerate only tracked regular files within the approved scope. Record path, mode, size and SHA-256 of bytes. Reject symlinks, traversal, missing files and oversized entries. Read from Git objects so working-tree changes cannot alter the snapshot.

## HW-TB-050 — Patch contract

Validate the operation list, exact fields, allowed path and before hash. Enforce UTF-8 and size limits and reject duplicate paths, NULs and no-op replacements. Stage changes in an isolated tree. Recheck hashes before promotion. Reject unknown operations with a bounded error.

## HW-TB-051 — Sandbox

Run trusted tests against a read-only staged source tree with an isolated network namespace, minimal environment and writable temporary storage. Expose only required system libraries. Enforce CPU, memory, output and wall-time limits. Probe isolation before accepting work. A missing sandbox blocks execution.

## HW-TB-052 — Decomposition

Split work into independently testable changes with explicit dependencies and one allowed target per self-development task. Put cross-file changes behind an approved multi-file scope. Each subtask has a contract, expected failure and rollback boundary. Reject splits that change trusted tests.

## HW-TB-053 — Deterministic execution

Pin interpreter, dependencies, test module names, locale and working directory. Record platform and tool versions. Use deterministic synthetic fixtures and seeds where applicable. Compare only compatible environments. Keep environment differences visible in results.

## HW-TB-054 — Execution receipt

Record task and attempt identity, pinned source, suite identity, command identifier, status, executed count, exit code and output hash. Store raw output privately with bounded retention. Mark process-reported evidence explicitly. Missing or contradictory fields prevent promotion.

## HW-TB-055 — Crash recovery

Persist stage transitions around reservation, inference, validation, verification and promotion. After restart reconcile external outcomes and Git refs before continuing. A completed matching receipt can be replayed. An uncertain send is quarantined with its reservation intact. Test termination at each stage.

## HW-TB-056 — Quarantine

Quarantine scope violations, sandbox failures and ambiguous execution state. Preserve the task, evidence hashes and reason. Release only after the cause is resolved and an authorized new attempt is recorded. Dependent tasks stay blocked. Test a malformed patch and interrupted verification.
