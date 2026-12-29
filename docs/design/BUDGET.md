# Budget, entitlement and accounting design

Scope HW-TB-025–032. Limits are local ceilings from the pinned design. Provider terms and account entitlements may impose stricter limits. A local estimate cannot certify external billing.

## HW-TB-025 — Quota policy

Apply the shared ceiling of 450 attempts per UTC day, 15 per rolling minute and 250000 tokens per rolling minute where applicable. Intersect these with verified account, provider, model and unit limits. Missing or expired entitlement denies dispatch. Keep policy version and effective limits on each reservation. No paid fallback.

## HW-TB-026 — Reservation transaction

Use one SQLite write transaction with an immediate lock. Check identity uniqueness, group mapping, cooldown and all applicable counters, then insert the reservation. Return a ticket before sending. Commit once. Reject atomically on any limit. After a dispatch attempt, retain the reservation even on timeout or provider failure. Test concurrent writers and rollback before commit.

## HW-TB-027 — Time windows

Store UTC timestamps for reservations and derive the UTC day explicitly. Count rolling windows against the same timestamp for the transaction. Define boundary tests at exactly 60 seconds and midnight UTC. Detect backward clock movement and pause admission when accounting becomes ambiguous. Use monotonic time only for elapsed durations.

## HW-TB-028 — Shared upstream groups

Map each provider account to an explicit shared group. When groups are configured, reject unmapped providers. Enforce the group and global counters together. A model change cannot create a fresh account budget. Reject conflicting group mappings during migration. Test two models and two aliases racing against one limit.

## HW-TB-029 — Legacy reconciliation

Import historical reservations idempotently using stable identities and a migration record. Preserve original databases. Treat unknown token bounds conservatively and stop on conflicting records. Run reconciliation before new dispatch and on restart. Compare totals before and after import and test a crash during migration.

## HW-TB-030 — Entitlement lifecycle

Store verified account mode, model allowlist, limits, verification time and expiry in private configuration. Require free-only use and disabled billing or overage where relevant. Expired, trial-only or unknown rights block admission. Re-enrollment changes only the chosen provider and preserves ledger history. A catalog listing alone grants no permission.

## HW-TB-031 — Budget prediction

Bound prompt size, output tokens, attempts and metered units before reservation. For Cloudflare use reviewed model rates with conservative bounds and reject unknown rates. Restrict model selection to attested accounts. If a credible bound cannot be established, defer. Keep estimates separate from actual provider usage.

## HW-TB-032 — Accounting invariants

Check unique reservation IDs, nonnegative counters, no dispatch without reservation, no refund after send, and no global or group overrun. Exercise multiprocess races, restarts, duplicate IDs, disk errors, clock shifts and migration replay. Reconcile local totals with provider observations without publishing credentials. A discrepancy pauses the affected provider.
