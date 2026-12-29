# HW-TB-029 — Historical quota integrity

This incremental change strengthens reconciliation of existing local ledgers.
It does not certify the full design task or a deployed runtime.

- Reject conflicting UTC days and timestamps, including a future timestamp
  crossing the current UTC day.
- Reject reused provider identities with conflicting creation timestamps.
  Inspect older provider rows when a shared ledger still marks the identity recent.
- Reject invalid provider units and reservation counters. Charge an unknown
  token bound at the shared ceiling, including malformed stored rate values.
- Retain a timestamp-less shared identity on the current UTC day and for a
  full rolling day. Failed reconciliation rolls back the ledger transaction.
- Preserve the legacy database read-only.

## Offline verification

Base source commit: `93645dbb5690448e049a60ad451422ff24b542c7`.

The new `test_quota_history_integrity.py` contracts reproduced failures before
the fixes. The following suite passed 48 tests with networking disabled in
the test environment and temporary SQLite databases:

```sh
python3 -B -m unittest -v test_quota_history_integrity test_quota_reconciliation test_multi_models test_shared_budget test_self_design test_upgrade_multi_models test_mixed_quota
```

This evidence covers local fixtures only. WSL installation, live provider
execution and account entitlements were not verified. No provider calls were
made.
