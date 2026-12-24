# HW-013 one-shot orchestration

Goal: eliminate per-task manual steps without enabling a permanent worker.

1. Apps Script maintains one pending envelope. Persist before send, retry only identical bytes, verify Drive readback. Never replace pending work.
2. Local one-shot runner reads configured private mailbox IDs, executes only synthetic tasks, republishes durable checkpoint on retry. No paid providers or private repository code.
3. Apps Script validates result identity and terminal status, writes inbox and log idempotently, clears pending only after both verified. Stale results are waiting, not failure.
4. Add a local bounded command that performs one cycle, with explicit timeout and no background scheduler. Apps Script invocation requires separately authorized private transport; do not expose a public endpoint or store broad OAuth tokens in public CI.
5. Acceptance: send failure before/after upload, stale output, partial Docs write, duplicate receive, restart recovery, full live synthetic cycle. No production authorization until all pass.
