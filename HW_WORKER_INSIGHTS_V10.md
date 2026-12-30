# Worker queue insights

The control snapshot now explains known queue blockers and distinguishes a
retry that needs a live Git check from one that requires reconciliation.
These counts do not guarantee that a task can run immediately. Provider
limits, worker concurrency and the live Git state are checked at execution.

The retry operation still checks the current feature ref and archives the
previous receipt. A failed receipt containing a commit cannot be retried
automatically. Historical results remain in the queue.

Run the new unit and SQLite integration tests from the repository root with:

```sh
python3 -B -m unittest -v test_worker_insights test_control_insights test_install_worker_insights_v10 test_worker_control
```

The v10 installer uses the guarded v9 switch and requires the new commit to
have the pinned v9 commit as its sole parent. It runs the new tests alongside
the existing preflight and offline suites before switching services. It
requires the existing free-only configuration and a working WSL sandbox.
It preserves credentials and quota history. Its process health check does
not verify provider inference or browser pairing.
