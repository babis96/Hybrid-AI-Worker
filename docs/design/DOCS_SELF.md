# Docs, scheduling and self-development

Scope HW-TB-073–088.

## HW-TB-073 — Log events

Append one compact event per attempt with a unique marker, task ID, status and approved public evidence. Read the current revision and reject conflicting markers. Retry ambiguous writes only after readback. Preserve prior FAIL events.

## HW-TB-074 — Pending slot

Maintain one nonce-bound Docs assignment at a time. Compare the full current slot and revision before clearing. A changed or conflicting slot pauses delivery. Test two writers and a lost response.

## HW-TB-075 — Docs resilience

Bound retry on 429 and transient server errors. Respect retry hints and preserve the original revision precondition. After an uncertain write, read back the marker before any retry. Surface persistent quota exhaustion as a wait state.

## HW-TB-076 — OAuth

Keep credentials in private host storage with owner-only permissions. Use only required document scopes and validate configured document identity. On expiry, refresh through the authorized flow or pause. Redact tokens and document IDs from public logs.

## HW-TB-077 — Browser watches

Persist explicitly armed conversation URLs. Rebind only a unique matching open tab. Scan in bounded round-robin batches. Closed tabs and browser sleep remain waiting. Native scheduling is managed separately.

## HW-TB-078 — Browser receipts

Persist nonce and content hash before acknowledging a download. Recover interrupted downloads by matching source and hash. Reject duplicate or ambiguous identities and stop admission at storage capacity. Preserve receipts on disarm.

## HW-TB-079 — Scheduled batches

Validate the local manifest against the pinned checkout. Require unique IDs, paths, test identities and earlier dependencies. Keep one Pending slot. Each task uses its pinned snapshot. Dependencies govern admission and do not silently merge edits.

## HW-TB-080 — Native scheduling

Track native action identity and actual run evidence separately from local manifest length and armed tabs. Record the observed run, matching Pending nonce and verified result. An installed extension or configured action does not establish a completed run.

## HW-TB-081 — Catalog governance

Validate append-only catalog ancestry, unique IDs, allowed targets and unchanged prior tests. Bind each assignment to a trusted contract and expected baseline failure. Reject unexpected files in catalog updates.

## HW-TB-082 — Seed reconciliation

Reconcile reported SD001–005 results against actual local feature history and matching test receipts. Require status, executed count, exit code, output hash and parent/commit. Missing local history remains unverified. Keep earlier failed attempts.

## HW-TB-083 — SD006/007

Require independent candidate and verification evidence for both tasks and their dependency chain. The offline fixture preflight establishes contract behavior only. Confirm the real feature ref and source before admitting new catalog work.

## HW-TB-084 — Replenishment

After all prior required tasks pass and refs agree, prepare at most two new scoped contracts. Use unique IDs, reviewed allowlisted targets, baseline failure and corrected fixture pass. Update only the catalog branch with expected-head protection.

## HW-TB-085 — Parallel self-development

Allow one or two slots for independent scopes. Reject overlapping target and test paths. Serialize promotion and revalidate parent drift. Record independent attempts and quota reservations.

## HW-TB-086 — Repair

Preserve failed evidence. Bound retries and classify failure cause. Requeue only an authorized task revision or repair attempt. Quarantine uncertain execution. Test repeated failure and restart during repair.

## HW-TB-087 — Promotion regression

Verify the promoted tree and trusted suite against the actual parent and commit. Run the independent check after rebase. Reject changes to trusted contracts. Keep the local feature ref separate from the service checkout.

## HW-TB-088 — Improvement maturity

Measure verified task throughput, regression rates and recovery time on held-out tasks. Review changes to the worker's own trust controls independently. A passing feature commit remains a release candidate until deployment review.
