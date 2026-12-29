# Persistent scheduled batches

The browser bridge and the local Docs queue have separate responsibilities. Neither creates native Gemini or ChatGPT scheduled actions.

## Browser bridge

Version 0.5.0 keeps an explicit list of up to 128 Gemini conversations in extension storage. Open a conversation with a concrete URL and select **Arm current conversation**. Repeat for each conversation to watch. **Recover current conversation** rebinds that URL to the current tab. **Remove current conversation** removes one entry and **Stop all** clears the watch list and alarm. Receipts remain stored.

The alarm requests a scan every 30 seconds. Each scan visits at most eight open tabs in round-robin order. Browser sleep, tab suspension and Chrome alarm scheduling can delay scans. A closed tab is not read. After a browser restart, a watch can rebind to one uniquely matching open URL. An ambiguous match waits for an explicit rebind. The extension does not submit prompts, open missing conversations or access the scheduler's private task list.

Proposal downloads use nonces and persisted hashes. Interrupted downloads can be recovered by their source URL. The receipt store retains up to 2,048 identities and stops accepting new receipts when full. Legacy stored receipts are migrated without retaining their source text. The popup reports watch count and the last scan's waiting and error counts.

## Local queue

The optional `scheduled_tasks` array in the existing private `cp-config.json` supports up to 128 tasks. Merge it with the existing configuration. Do not replace `tasks` or change the pinned `commit`. The existing service needs `cp_enabled` and `scheduled_doc_enabled` to be true. Batch delivery also requires `github_delivery_enabled`, `cp_delivery_enabled` and `scheduled_batch_delivery_enabled`, along with the existing private repository and branch controls. The installer does not enable these flags.

Each entry has exactly `id`, `path`, `test`, `objective` and `depends`. Use IDs such as `HW-SCHEDULED-001`. The module and its test must be regular tracked files at the configured checkout's pinned commit. Module basenames must be lowercase `.mjs` names and test basenames must end in `.test.mjs`. The test must execute exactly three checks. Dependencies may refer only to earlier entries. Duplicate target paths are rejected.

An illustrative entry follows. The paths must exist in the actual pinned checkout before it can run.

```json
{
  "id": "HW-SCHEDULED-001",
  "path": "lib/example.mjs",
  "test": "lib/example.test.mjs",
  "objective": "Describe the approved change.",
  "depends": []
}
```

Only one Pending Doc slot is occupied at a time. The worker publishes the next eligible task, accepts a nonce-matched proposal download, runs the pinned baseline and candidate in the existing sandbox, then records the result in the common Log and clears the matching Pending document. Dependencies wait for PASS. Changed task identities, conflicting documents and incomplete evidence pause the affected task. New batch delivery is disabled by default and requires a separately precreated private implementation branch at the pinned parent.

A batch is a list of independent edits against the same pinned snapshot. Dependencies control admission order. They do not merge earlier patches into later snapshots. The manifest does not create external scheduled actions or infer new tasks from an unverified result. The existing scheduled review can propose new approved entries after checking the common Log and actual results.

## Installation and verification

Run `upgrade_scheduled_batch.py FULL_COMMIT_SHA` on WSL only after the previous pinned runtime is active. The installer checks free-only configuration, service identity, idle queue and the required sandbox. It runs offline regression tests before switching the user service. It preserves configuration and quota history. If a failed switch has already created new batch state, the installer stops the service for recovery. It never restores an old database over new reservations.

Load the `browser_bridge` directory printed by the installer as an unpacked Chrome extension. Remove or disable the older copy before enabling the new one. The browser bridge requires Chrome 120 or newer. Browser installation and actual Gemini scheduled execution must be verified on the user's machine.

The offline tests use real SQLite and mocked Docs and Chrome APIs. Node's TAP summaries are process-reported. The gate rejects skipped, cancelled, TODO, missing or inconsistent test results. A live provider call, billing status and browser execution require separate evidence.

## Validation snapshot

At development time, 96 targeted Python tests and 33 browser-bridge Node tests passed. The Python batch test exercised 100 sequential SQLite and mocked Docs cycles. The Node worker harness exercised 100 watches, restart and interrupted downloads.

The full Python discovery run had 330 tests with 5 failures and 7 errors. The pinned parent had the same 12 failing test names across 312 tests. This environment could not create the namespaces required by `bwrap`, and the parent also contained failing legacy contract tests. Real sandbox execution, browser installation and Google operations remain unverified here.
