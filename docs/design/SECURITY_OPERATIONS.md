# Security and operations

Scope HW-TB-089–104. Controls are proposed for implementation and verification on the target host.

## HW-TB-089 — Secret storage

Use owner-only directories and files. Reject symlinks and unsafe permissions. Read keys only in the transport process. Rotate locally and revoke compromised keys. Test with synthetic secrets and unsafe filesystem modes.

## HW-TB-090 — Network egress

Allow only reviewed provider and integration endpoints. Enforce TLS and reject redirects. Sandbox candidates have no network. Separate local Ollama loopback access from external endpoints. Test redirect and endpoint substitution.

## HW-TB-091 — Project authorization

Bind each approval to project, source commit, files, suite and allowed actions. Use separate credentials and worktrees. Reject cross-project paths and expired approvals. Record authorization changes.

## HW-TB-092 — Untrusted inputs

Treat Docs, provider text and patches as data. Parse bounded schemas and validate scope independently. Never execute instructions embedded in task text. Test prompt injection and path escape fixtures.

## HW-TB-093 — Redaction

Use an allowlist of public receipt fields. Remove credentials, private paths, document IDs and prompts. Scan staged public artifacts for synthetic secret markers. Block publication on uncertain classification.

## HW-TB-094 — Stop and resume

Stop new admission, persist in-flight state and reconcile uncertain external actions. Resume after checking identity, quota and isolation. Provide a local stop control and redacted reason. Test stop during each stage.

## HW-TB-095 — Supply chain

Pin dependency versions and hashes. Record licenses and source provenance. Review updates in a feature branch with regression results. Reject unexpected dependency changes.

## HW-TB-096 — Security tests

Exercise traversal, symlinks, forged results, unauthorized refs, secret leakage and cross-project access with synthetic fixtures. Record negative controls and residual risks. Require independent review for changes to trust controls.

## HW-TB-097 — Hosting assessment

Compare WSL, Linux VM, Android and bounded CI against uptime, isolation, disk durability and cost. Verify current free entitlements before provisioning. CI is bounded execution. A device must remain available for local service operation.

## HW-TB-098 — Service lifecycle

Use systemd user service supervision on supported Linux hosts. Define start, graceful stop, restart limits and health checks. Verify effective process identity. Test host reboot and repeated crashes.

## HW-TB-099 — Storage

Use durable SQLite transactions and WAL where supported. Monitor free space and integrity. Back up queue, ledger and feature refs consistently. Test restoration to a separate directory and reconcile newer state.

## HW-TB-100 — Disaster recovery

Restore a snapshot in an isolated environment. Compare ledger totals, task attempts and Git refs with the latest receipts. Quarantine uncertain actions. Document recovery point and elapsed time.

## HW-TB-101 — Interruptions

Pause dispatch on network loss or suspended host. Persist reservations before external calls. Resume from reconciled state after connectivity returns. Test loss during request and during delivery.

## HW-TB-102 — Monitoring

Publish redacted heartbeat, pinned runtime identity, queue progress and provider eligibility. Measure freshness separately from service state. Alert on stale progress, recurring failures and storage pressure.

## HW-TB-103 — Incident runbook

Provide local read-only diagnostics for disk, service identity, queue, ledger and sandbox. Classify quota, authentication and storage failures. Include recovery actions and escalation boundaries. Preserve evidence.

## HW-TB-104 — Host acceptance

Require actual host identity, sandbox probe, pinned offline checks and one authorized bounded task with a matching receipt. Observe restart recovery. A process heartbeat alone is insufficient.
