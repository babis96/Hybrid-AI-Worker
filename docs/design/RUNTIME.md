# Runtime convergence and installation

Scope HW-TB-009–016. This design targets a future reviewed installation. No host state was changed. Planning baseline `8efa59924494fc3cdb9311d35afa05cb472d7439`.

## HW-TB-009 — Runtime lineage

The direct-upgrade base descends from the persistent scheduled-batch and free multi-provider commits. The self-development catalog is a separate divergent line. Use the direct-upgrade line as the candidate runtime and the catalog as a separately validated input. Compare actual file blobs and dependency interfaces before porting any catalog changes. Preserve the local feature branch and its parent history. Do not merge a catalog branch into the service checkout.

Acceptance requires pinned ancestry, a file-level comparison and an offline regression matrix for each intended component. Reject a target with unrelated history or unreviewed changes. The branch inventory records the observed relationships.

## HW-TB-010 — Runtime identity

Define a local read-only receipt with schema version, unit active state, effective ExecStart, process executable and working directory, pinned checkout SHA, dirty-tree flag, configuration version, sandbox probe and observation time. Resolve the actual process and systemd properties independently. Store sensitive paths locally. Publish only a redacted status and public SHA.

A mismatch or missing observation yields UNKNOWN or BLOCKED. A service heartbeat alone cannot identify the runtime. Test stale overrides, PID reuse and a process from another checkout.

## HW-TB-011 — Preflight

Check the recognized service identity, free-only configuration, idle queue and local Git ref, filesystem health, permissions, free disk and required executables. Probe bubblewrap with a minimal network-isolated command. Verify a clean target checkout and run offline Python and Node regression suites. Check backup readability and recovery capacity.

Any failed check stops before changing the service. Recheck identity and queue state immediately before stopping. A busy queue waits for completion. An unsupported sandbox blocks execution.

## HW-TB-012 — Migration ledger

Use a versioned migration record in SQLite with a unique migration ID. Import legacy quota reservations in one transaction. Replays must preserve counts and identities. Conflicting account groups or inconsistent histories stop migration. Unknown token bounds consume the conservative configured bound. Retain the old databases and record the source digest locally.

A dry run reports counts and conflicts without changing state. Test interruption before and after commit, repeat import, concurrent access and conflicting identities.

## HW-TB-013 — Upgrade transaction

Stage a clean pinned checkout, verify dependencies and tests, write a new user-unit override without replacing unrelated overrides, then reload and inspect effective ExecStart. Stop the old service only after preflight and idle checks. Back up queue and ledger, reconcile quota history, snapshot state, start the target and verify its process identity.

Persist stage and local fingerprints. A restart during an incomplete switch requires inspection of the effective unit and state. No external inference occurs during the switch.

## HW-TB-014 — Rollback

If startup fails, stop the target and compare queue, ledger and feature-ref fingerprints with the pre-start snapshot. If no new state exists, remove only the override created by the transaction, reload and restart the previous version. If state changed or cannot be read, keep the service stopped and retain all new records for reconciliation.

Test failures before stop, after override creation, after migration and after a new reservation. Never restore an old database over newer reservations.

## HW-TB-015 — Host portability

Linux and WSL use the existing systemd user unit and bubblewrap adapter. A host capability probe reports Git, Python, Node, namespaces, writable storage and service manager availability. Android Termux can inspect public status and prepare scoped work where supported. It cannot inherit the Linux sandbox guarantee. A missing isolation backend blocks candidate execution.

Remote hosting requires a separately reviewed free entitlement, storage durability and access boundary. Assess uptime, backup and resource limits before provisioning. No host is provisioned by this design.

## HW-TB-016 — Reproducible installation

Pin the target commit and interpreter/dependency versions. Record dependency hashes or lockfiles, platform, test suite identities and results. Recreate an isolated checkout and run the same preflight on a clean host. Preserve operator configuration and queue state. Document installation and recovery steps with a redacted receipt.

Acceptance requires repeatable offline checks and a separate observed host receipt for runtime certification. No installation was executed for this design.
