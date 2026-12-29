# Free model routing

This implementation extends the existing free-only worker. It is an opt-in
feature of the implementation branch. Publishing source does not install it
or prove that any provider is available in WSL.

## Routing

One task has at most eight reserved dispatches and at most three distinct
models per provider. The router prefers providers not yet tried, then uses
contract history and a deterministic tie break. Quota, cooldown, input bounds,
and account attestations can reduce the number of usable choices. There is no
requirement to exhaust the budget. A model is not tried twice in the same task.

A syntactically valid candidate is not a successful implementation. The
approved contract must execute completely. An ordinary, evidenced failure
allows another candidate within the same dispatch budget. Missing, incomplete,
or erroneous evidence stops the retry. Only a verified candidate is promoted.
Model health is updated after the contract outcome. Reports retain bounded
status, execution count, exit code and output hash without source or test output.

## Accounts and quotas

The quota transaction counts all providers sharing the same account group
together. A provider must map to one group and every entry in a group must
use the same limits. Existing reservations remain part of the calculation.
Use the same group only when the upstream account is actually shared.
The global budget and existing provider-specific limits still apply.

## Optional Kilo enrollment

Kilo is disabled until explicitly enrolled in the private registry. The
catalog filter requires an explicit `:free` ID and zero prompt and completion
prices. It rejects automatic routing IDs. Enrollment requires the usual
free-only confirmation and a separate confirmation that BYOK, paid balances,
and organization guardrails cannot incur charges. The request disables
provider fallback and sets zero prompt and completion price ceilings.
The operator must verify the account conditions and limits before enrollment,
and renew the attestation after expiry. Catalog price alone is insufficient
evidence of account billing or production access. No key belongs in Git.

Reference documentation
- https://kilo.ai/docs/gateway/api-reference
- https://kilo.ai/docs/gateway/usage-and-billing

## Verification

The offline suite exercises routing, shared SQLite reservations across
processes, candidate failure and recovery with local Git and real unittest
contracts, and Kilo enrollment and request construction using fixtures.
The test environment blocks network connections. It performs no inference.
Runtime installation, actual provider access, billing settings, and production
execution require separate evidence.
