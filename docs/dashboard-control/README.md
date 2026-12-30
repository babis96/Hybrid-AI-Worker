# Hybrid Worker dashboard controls

## Purpose and boundaries

The local dashboard provides an operator interface for the running worker. The existing worker, queue, verified model registry, quota ledger, self-development catalog and candidate verifier remain the authorities for execution. The dashboard does not execute generated code or alter credentials. All changes are recorded in the existing queue database.

The design backlog is `HW_DASHBOARD_CONTROL_BACKLOG.json`. Its implementation status describes offline verification. Installation and live behavior on the user's WSL host require the installer check described below.

## Architecture

```mermaid
flowchart TD
  A[Local browser] --> B[Dashboard API]
  B --> C[Operator state and audit]
  C --> D[Worker admission and claims]
  D --> E[Existing routing and verification]
  C --> F[Existing canary campaign]
```

The dashboard reads a consistent SQLite snapshot. A change requires a same-origin JSON POST, a per-process CSRF token, a unique request ID and the current revision. A single immediate transaction checks the revision, performs the bounded change and writes the audit record. Repeating the same request ID and body returns the original revision. Conflicting revisions return HTTP 409.

The worker initializes additive tables in `service-backlog.db`. Queue claims and control changes share the same SQLite transaction lock. The dashboard never creates the database or runs shell commands. Provider and model exclusions are independent, so resuming a provider preserves individual model exclusions.

## Actions

| Action | Effect | Bound |
| --- | --- | --- |
| Pause or resume dispatch | Stops new claims and admission, including managed canaries | Running work can finish |
| Pause or resume self-development | Stops new self-development claims and admissions | Existing configuration must enable self-development |
| Set parallelism | Changes the effective free-api limit | 1 through the configured maximum, at most 2 |
| Pause or resume provider | Excludes or restores a provider for new requests | Only locally verified providers |
| Enable or disable model | Changes an individual model exclusion | Only existing verified models |
| Cancel or restore | Moves pending work to or from CANCELLED | Running work cannot be cancelled |
| Set priority | Changes ordering of pending work | 0–100, dependencies still apply |
| Retry failed self task | Requeues a failed self task with no recorded commit and an unchanged development ref | At most three retries, prior results retained |
| Request catalog priority | Prefers a reviewed self task at the next admission cycle | Existing dependency, capacity, scope and verification checks still apply |
| Withdraw catalog priority | Removes the preference before admission | Normal automatic admission can still select the task |

Model exclusion takes effect when the next dispatch is checked. A request already admitted or sent can finish. No control can grant paid access, bypass a cooldown, change provider keys, alter task scope, increase the global quota or promote code without existing checks.

## Data and recovery

The operator state, exclusions, priority overrides, request preferences, audit and retry history are additive tables. The worker keeps the original queue payload and result contracts. Retried results are archived before the task is requeued. The development ref must still match the failed task’s pinned parent. Interrupted or running tasks cannot be replayed through the dashboard. A pending task retains its dependency checks and any existing backoff.

The HTTP server binds to 127.0.0.1. Host, Origin, fetch-site, content type, request size, CSRF token and action allowlists are checked. Local users with access to the browser or host can operate the dashboard. It is not designed for public exposure. No secret values or task source are returned by the control API.

The installer fetches a pinned commit into a separate clean checkout, checks its parent, runs offline tests and a read-only dashboard check, verifies effective user systemd overrides, then stops the worker gracefully. It backs up the queue with SQLite's backup API before starting the new services. Existing quota databases and credentials remain in place. If switching fails, it removes only its own overrides and restores the previous services when the queue is safe. Interrupted work leaves the worker stopped for recovery. The installer does not send inference requests. The existing recognized Cloudflare canary is wrapped to honor dispatch and model exclusions without changing its schedule or manifest.

## Validation

From the repository root run

```bash
python3 -B -m unittest -q test_worker_control test_control_routing test_orchestrator_integration test_multi_routing_integration test_self_development test_self_candidate_routing test_cp_service
(cd hybrid-dashboard && python3 -B -m unittest -q test_install_worker_control_v6)
(cd hybrid-dashboard/control-v6 && python3 -B -m unittest -q test_control_ui test_dashboard_ui test_dashboard_data)
```

These tests use local fixtures and mocks. Live service state and real provider availability are established only after installation on the host. The control page is at `http://127.0.0.1:8765/manage`.

## Remaining operational boundaries

Service restart, credential enrollment, paid-tier changes, arbitrary commands and editing unreviewed task definitions are intentionally outside this local control surface. A remotely accessible dashboard would need a separate authentication, authorization and deployment design. Before extending the control surface, add acceptance tests for the proposed action and update the design backlog.
