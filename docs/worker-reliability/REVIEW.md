# Worker reliability review

## Evidence

The synchronized control snapshot showed an active service, 28 configured
models, 9 passed tasks, 40 failed tasks and no pending or running tasks.
All seven self-development tasks had passed. The snapshot did not include
the historical failure reasons. Those reasons cannot be inferred from task
names or model availability.

## Changes

- Report whether the installed self-development catalog is exhausted, paused,
  blocked by dependencies or awaiting recovery.
- Permit independent, reviewed work after a failed task with no recorded
  commit, subject to the existing feature-ref reconciliation check. An
  interrupted task or a failed receipt claiming a commit still requires review.
- Show safe failure categories and record a bounded category for new
  interruptions. Raw exception messages, prompts and credentials are excluded.
- Preserve dotted task IDs in the control snapshot and allow their bounded
  operator actions. The site accepts old and new snapshots.
- Extend the reviewed catalog with two pinned task-planning contracts.
  Their tests establish the expected baseline failures before execution.
- Clarify that model response counts and final outcomes of linked tasks are
  different measurements. Linked tasks may involve multiple models.

## Deployment and limits

The installer checks the pinned source and offline tests, waits for an idle
queue, backs up the queue and switches the existing user services with rollback.
It preserves credentials and quota history. The installer sends no inference
requests. Once restarted, the enabled worker may consume its existing free
quota to execute the two reviewed tasks.

The read-only diagnostic reports categories from the actual local receipts.
Older receipts without evidence remain unknown. No historical failure is
automatically relabeled or retried. Further catalog entries require a reviewed
release and pinned contracts. Production behavior and provider availability
require observation on the WSL host.
