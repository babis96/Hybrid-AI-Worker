# MASTER_DESIGN.md — Hybrid-AI-Worker

Single source of truth reconstructed from actual repository files, commits, and executed test logs on branch `implementation/parallel-providers` (without modifying `main`).

## 1. Architecture & Subsystem Inventory
- **Quota, Rate & Ledger Core:** `contracts.py`, `ledger.py`, `shared_budget.py`, `acceptance_budget.py`, `adversarial_budget.py`, `parallel_api.py`, `anchored_provider.py`.
- **Orchestration & Routing:** `orchestrator.py`, `orchestrator_service.py`, `dispatcher.py`, `dispatch_cli.py`, `dispatch_runners.py`, `dispatch_checkpoint.py`, `engine.py`, `cycle.py`, `runner.py`, `bounded_loop.py`, `task_router.py`, `task_policy.py`, `quality_gate.py`, `patch_engine.py`, `targeted_patch.py`.
- **Backlog, Discovery & Repair:** `backlog.py`, `backlog_bridge.py`, `backlog_live.py`, `backlog_repair.py`, `private_backlog.py`, `parallel_backlog.py`, `parallel_consumer.py`, `discovery_audit.py`, `discovery_cli.py`, `discovery_fixture.py`, `discovery_repair.py`, `repair_cycle.py`, `repair_probe.py`, `offline_repair_cli.py`.
- **Delivery, Proposals & External Integrations:** `github_read.py`, `github_write.py`, `github_proposal.py`, `proposal_cli.py`, `proposal_delivery.py`, `proposal_import.py`, `delivery_plan.py`, `delivery_transaction.py`, `approval_cli.py`, `approval_delivery.py`, `approved_inbox.py`, `approved_scope.py`, `approved_worktree.py`, `durable_mailbox.py`, `oneshot_inbox.py`, `google_docs_adapter.py`, `docs_cycle.py`, `scheduled_cli.py`, `scheduled_doc.py`, `scheduled_trial.py`, `gemini_transport.py`, `oauth_transport.py`, `node_acceptance.py`, `playwright_guard.py`.
- **Browser Extensions & Bridges:** `browser_bridge/*`, `cp_bridge/*`, `hw35_bridge/*`, `hw36_bridge/*`, `hw33_*.py`, `hw35_*.py`, `hw36_*.py`, `hw37_cli.py`, `cp_capture.py`, `cp_cli.py`, `cp_runner.py`, `cp_service.py`, `cp_setup.py`.
- **CI Workflows:**
  - `.github/workflows/synthetic.yml` (`push` on `implementation/execution-engine` & `implementation/parallel-providers`, `workflow_dispatch`; runs `node --test` on 4 `browser_bridge` specs + `python3 -m unittest -v`).
  - `.github/workflows/browser-bridge-certification.yml` (`workflow_dispatch` only; runs `browser_bridge/*.test.cjs`, packages `browser_bridge.zip` + sha256 artifact).

## 2. Verified Current State (Evidence-Backed)
| Axis | Status | Evidence / Notes |
|---|---|---|
| Shared quota (`450/500`, `15 RPM`, `250k TPM`, rollback, daily reset, concurrency) | Implemented & Locally Verified | `ledger.py`, `shared_budget.py`, `contracts.py`, `test_mixed_quota.py` (`0ed9b1f`, `artifacts/test-logs/mixed_quota_20261224_015652.log`, `EXIT:0`). |
| Windows SQLite handle cleanup in `test_mixed_quota.py` | Fixed & Pushed | Replaced `sqlite3.connect` context managers with `contextlib.closing` + explicit `commit()` (`0ed9b1f`). |
| Browser bridge / CP003 / HW33-HW37 / Docs cycles | Partially Implemented / Mixed Cert | Extensive code & `HW-009`..`HW-037` docs exist, but prior certifications were withdrawn in history (`1826809`, `8341a34`, `6562942`). |
| Autonomous multi-project worker end-to-end | Pending / Uncertified | No single verified end-to-end run across all 60+ `test_*.py` and `*.test.cjs` suites recorded in this session. |

## 3. Fragmentation, Contradictions & Code Findings
- **Minimal README:** `README.md` contains only `# Hybrid-AI-Worker`.
- **Certification withdrawals:** Commits `1826809`, `8341a34`, and `6562942` explicitly withdrew prior certifications, proving historical docs cannot be trusted without fresh execution.
- **Branch divergence:** `remotes/origin/implementation/execution-engine` exists alongside `implementation/parallel-providers`; cross-branch parity has not yet been audited.
- **Hardcoded result contract:** `contracts.py` `result()` sets `'tests_executed': False`.
- **Rate-table identity collision risk:** `shared_budget.py` creates `api_rate (identity TEXT PRIMARY KEY, ts REAL, tokens INTEGER)`. Re-using the same `identity` within the window raises `sqlite3.IntegrityError` instead of returning `False`.

## 4. Open Work & Dependencies
1. **Quota & Ledger Hardening** (blocks parallel multi-lane execution) ->
2. **Full Suite Verification (`synthetic.yml` parity)** (blocks safe branch merge/PR) ->
3. **Cross-Branch Audit (`execution-engine` vs `parallel-providers`)** (blocks consolidation) ->
4. **Orchestrator / Docs / Bridge End-to-End Certification** (blocks autonomous multi-project runs).

## 5. Acceptance Criteria & Execution Order
1. **Gate 1 (Quota):** `python -m unittest -v test_mixed_quota` exits `0` on Windows and Linux; `api_rate` duplicate-identity behavior is explicitly tested or handled.
2. **Gate 2 (Repo Hygiene):** `.gitignore` excludes `__pycache__/` and transient test logs; no untracked artifacts left after commits.
3. **Gate 3 (Synthetic CI Parity):** Run `node --test` targets from `.github/workflows/synthetic.yml` and full `python -m unittest -v` with saved logs.
4. **Gate 4 (Branch Safety):** All work stays on `implementation/parallel-providers` (or dedicated feature branch); `main` remains untouched without explicit approval.

## 6. References
- Branch: `implementation/parallel-providers`
- Key commits: `0ed9b1f` (SQLite cleanup fix), `a241774` (mixed quota suite), `1826809` / `8341a34` / `6562942` (withdrawn certifications), `4786ac8` (450 daily cap).
- Existing docs preserved: `DESIGN.md`, `INTEGRATION.md`, `OAUTH_DESIGN.md`, `GA-001-AUDIT.md`, `CP003-*-CERTIFICATION.md`, `HW-*.md`.