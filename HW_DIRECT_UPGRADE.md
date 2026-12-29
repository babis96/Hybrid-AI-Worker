# Direct runtime upgrade and quota reconciliation

The direct installer upgrades a recognized user service to a pinned descendant
of the persistent scheduled-batch runtime. It does not replace the local
self-development repository, its feature ref, credentials, or queue.

Before switching, the installer checks the running process and unit, validates
self-development receipts against the local Git history, checks the sandbox,
and runs offline regression suites. It stops the service only after preflight
and backs up the queue and shared ledger. It reconciles historical reservations
before restarting the service.

The reconciliation step imports recent provider reservations and counts unknown
legacy requests once globally and against every configured provider. Missing
token bounds are treated conservatively as 250,000 tokens. This can temporarily
defer requests. Conflicting account groups or aggregate usage stop the upgrade
for review. Existing databases remain in place.

Legacy calls to the fixed Gemini endpoint share the model's attested provider
limits with multi-model calls when the model registry exists. An absent or
expired attestation denies the request. The enrollment and certification tools
also reconcile history before reserving quota.

Run `python3 upgrade_direct.py FULL_COMMIT_SHA` from a verified checkout.
The commit must descend from the persistent scheduled-batch commit. A failed
health check rolls back the unit only when no new queue, quota, or local Git
state was observed. Otherwise the service remains stopped for reconciliation.
The installer checks process health for six seconds after starting. This does
not certify real inference, provider billing, browser login, or long-term uptime.
