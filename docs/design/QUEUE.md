# Task coordination and durable queue

Scope HW-TB-017–024. Proposed design for the existing queue and Docs integrations. Keep adapters compatible with current task formats until a migration is reviewed.

## HW-TB-017 — Canonical task envelope

Define a versioned internal envelope with task_id, revision, project, scope of paths and hashes, dependencies, priority, suite identity, risk, approval reference and budget. Keep credentials and full private prompts out of public receipts. Validate types, unique IDs, canonical path rules and pinned commit before admission. Map current lane payloads into this envelope with explicit adapters. Reject unknown schema versions and conflicting revisions.

Acceptance includes a valid existing task, duplicate identity with different content, missing approval and cross-project scope rejection.

## HW-TB-018 — State machine

Use the existing persisted states where possible. Map proposed to approved, then pending, running, verified and delivered. Deferred returns to pending at its recorded eligibility time. Failed and interrupted require explicit recovery or a new attempt. A verified local promotion and a remote delivery are separate outcomes. Persist each transition with the claim token and attempt identity in one transaction. Terminal receipts are immutable.

Reject stale tokens and illegal transitions. On crash after dispatch, preserve the reservation and reconcile before retrying.

## HW-TB-019 — Planning and execution separation

Keep HW-TB specifications on the design branch. Existing self-development and scheduled manifests remain the only reviewed executable assignments. A design may produce a proposed implementation scope with tests and dependencies. Admission requires the existing approval path, a pinned source and valid independent contracts. No automatic import of the planning JSON.

Test that a design-only ID cannot enter the runtime queue.

## HW-TB-020 — Dependency graph

Validate unique IDs and existing dependencies when loading a manifest. Reject cycles with a topological traversal. A task is ready only when all required predecessors have verified PASS receipts for the relevant revision. Order ready tasks by priority, age and stable ID. A changed predecessor invalidates dependent readiness until reconciled.

Test missing dependencies, cycles, failed predecessors and deterministic ties.

## HW-TB-021 — Atomic claims

Use the existing SQLite transaction boundary. Claim a pending task only when its dependencies, lane and path conflicts permit it. Store a random fencing token and attempt number with the state change. Every checkpoint and finish must match the token. Recovery marks uncertain running work interrupted. A replacement claim must follow reconciliation.

Test competing processes claiming the same task and simultaneous tasks modifying the same path.

## HW-TB-022 — Idempotency

Derive an immutable task identity from project, task ID and revision. Give each external attempt a unique reservation identity. Bind receipt delivery to task identity, nonce, source and candidate hashes. Identical replay returns the prior receipt. Changed payload under the same identity is a conflict. Record intent before external dispatch and reconcile unknown outcomes.

Test restart between reservation and dispatch, response loss and repeated receipt publication.

## HW-TB-023 — Cross-AI coordination

The shared Log records task events and evidence. Pending contains at most one matching Docs assignment. Agents read current revisions before claiming, use guarded append and clear only the matching nonce. Local queue state governs local claims. Conflicting external events pause the task for reconciliation. Public status contains only approved redacted fields.

Test simultaneous proposals and changed Pending content.

## HW-TB-024 — Scheduling fairness

Choose only eligible tasks. Sort by risk gate, priority, age and stable ID within each lane. Reserve bounded slots for independent work and prevent one project from monopolizing capacity. Aging can raise priority within an approved risk tier. Record skip reasons and next eligibility time.

Test starvation under sustained arrivals, exhausted providers and path conflicts. Preserve deterministic selection for the same queue snapshot.
