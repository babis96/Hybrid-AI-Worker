# Consolidated release gate evidence

At 7d30cb2 user WSL output confirms 302/302 tests in 17.689s, 200 catalog tasks, Docs connected, pending empty. Deployment denied. Eight blockers: master pin configuration; scheduled docs disabled; missing master-approvals.json; missing master-scheduled-items.json; full QBE-001 acceptance; uncertified scheduled CP approval adapter; uncertified live Gemini receipt roundtrip; uncertified production rollback compatibility. No production changes. The gate intentionally always denies deployment until replaced with evidence-based release checks.
