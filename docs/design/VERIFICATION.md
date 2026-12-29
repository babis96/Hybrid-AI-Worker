# Verification, evidence and promotion

Scope HW-TB-057–072. Proposed acceptance contracts for future implementation.

## HW-TB-057 — Baseline

Pin trusted suite identity and expected count. For a corrective task require the nominated failure, the exact count and no unexpected errors. A baseline already passing follows an explicit already-satisfied verification path. Test missing and unexpected failures.

## HW-TB-058 — Candidate gate

Require successful exit, exact positive count, no failures, errors, skipped or cancelled checks, and unchanged trusted suite. Reject incomplete evidence. The current quality gate reads status fields, so strengthen contradictory-evidence checks before relying on it as a general certification gate.

## HW-TB-059 — Independence

Keep verifier, test contracts and policy outside the candidate write scope. The current self-development allowlist includes task_policy.py and quality_gate.py, and self_verifier imports task_policy. Treat changes to these trust components as requiring an independently pinned verifier and separate review. Keep candidate execution isolated from host credentials.

## HW-TB-060 — False PASS

Validate structured receipts against independent observed process results. Reject forged status, zero tests, skipped tests, modified test hashes and contradictory exit codes. A process-reported summary is weaker than an independently observed check. Include a candidate that attempts to print a fake summary.

## HW-TB-061 — Regression matrix

Pin parent and candidate suite lists. Compare results with identical environment and test identities. Classify pre-existing failures, platform incompatibilities and new regressions separately. Block release on new failures and document any accepted historical exceptions.

## HW-TB-062 — Negative controls

For each critical gate introduce a controlled invalid fixture. The verifier must reject it for the expected reason. Include duplicate reservation, stale hash, missing entitlement and unsafe path cases. Run mutation tests only on temporary synthetic copies.

## HW-TB-063 — Receipt integrity

Bind task ID, revision, attempt, source commit, suite hash, candidate hash, baseline and candidate outputs, exit codes, executed counts and promotion parent/commit. Store raw evidence privately. Publish only approved redacted fields. Missing bindings block certification.

## HW-TB-064 — Certification levels

Track design review, offline tests, target-host observation, real task verification and endurance separately. Every claim names its scope, time and source SHA. Invalidate affected claims after a version or entitlement change. Retain historical failures.

## HW-TB-065 — Git permissions

Separate read and write credentials. Restrict writes to approved private repositories and feature refs. Deny main and unknown destinations. Use local feature promotion for self-development. Test denied repositories and missing authorization.

## HW-TB-066 — Commit construction

Build from a pinned parent with a temporary Git index. Preserve tracked modes and allow only approved target blobs and reviewed new tests. Compare the resulting tree diff with the approved scope. Commit without running repository hooks.

## HW-TB-067 — Ref update

Acquire the existing promotion lock and resolve the current feature head. Use compare-and-swap with the expected parent. Reject checked-out worktree conflicts. Persist the resulting commit in the task receipt. Test concurrent updates.

## HW-TB-068 — Parent drift

If the current feature ref descends from the pinned parent, compare target and trusted test blobs. Permit rebase only when all scoped inputs are unchanged. Re-run verification against the new parent before promotion. Reject unrelated or rewritten history.

## HW-TB-069 — Private delivery

Require explicit approval, private repository verification, expected parent and scoped diff. Persist delivery intent. After a response, verify remote head and matching tree. On uncertain outcome, reconcile before retrying. Reject conflicting head changes.

## HW-TB-070 — Public boundary

Public commits contain only public-safe design or synthetic fixtures. Prevent private source, task text, credentials, document identifiers and local paths from entering public artifacts. Check the staged diff and generated outputs. Unknown classification blocks publication.

## HW-TB-071 — Rollback

Preserve promoted commits and receipts. Revert through an approved commit or a separately reviewed ref recovery. Retain ledger history. A runtime rollback requires the installation transaction and state reconciliation. Test rollback after a new reservation.

## HW-TB-072 — Release separation

A local feature commit is a candidate for release review. Deployment requires a pinned runtime, offline regression, target-host preflight and explicit operator action. Observe actual process identity and verify post-start state. No autonomous release from a passing task.
