# HW24 isolated reservation harness

Checkpoint d1462e6. Executed Python unittest against a transcription of ProviderQuota with a simplified registry loader, not the exact repository module. Synthetic quotas only. No external API calls. Full source and registry validation certification remains pending.

```text
test_disabled (__main__.Regression.test_disabled) ... ok
test_duplicates (__main__.Regression.test_duplicates) ... ok
test_exhaustion (__main__.Regression.test_exhaustion) ... ok
test_isolation (__main__.Regression.test_isolation) ... ok
test_multiprocessing (__main__.Regression.test_multiprocessing) ... ok
test_persistent_configuration (__main__.Regression.test_persistent_configuration) ... ok

----------------------------------------------------------------------
Ran 6 tests in 0.366s

OK
```

Four forked processes, twenty attempts, shared quota five. Separate SQLite infrastructure probe: 1 test passed in 0.233s. No production dispatch certification.
