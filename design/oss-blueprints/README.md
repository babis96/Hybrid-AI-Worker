# OSS implementation blueprint library

Design only; no provider activation, paid calls or main changes.

Each blueprint has a Markdown design, machine-readable JSON manifest, candidate Python implementation and offline tests. Keep upstream references pinned to commit and blob; record symbol and line range, license and notices before copying. Prefer original adapters and dependencies over vendoring. Never label untested candidates certified.

Layout:
- index.json: blueprint IDs, backlog IDs, dependencies, status
- <id>/design.md: source evidence, algorithm, changes, integration contracts, failure cases
- <id>/manifest.json: source URL, commit, blob, license, symbols, dependencies, acceptance criteria
- <id>/candidate.py: original or license-cleared implementation
- <id>/test_candidate.py: offline tests
- <id>/evidence.json: actual test results only

Initial blueprint order: atomic attempt admission (OSS-004/017/067/068/077/082), repository context (OSS-037–042/061–065/073–076), guarded model adapter (OSS-066/078–081/084), persistent queue, sandbox, local inference, independent QA, telemetry, optimization.

Source evidence: mini-SWE-agent retry utility at https://github.com/SWE-agent/mini-swe-agent/blob/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e/src/minisweagent/models/utils/retry.py ; blob 055d4b6fd4f57c1420dfa7622a8fe24148354548. Symbol retry: Tenacity wrapper with default 10 attempts and exponential wait 4–60 seconds. Adaptation: disable nested retries, reserve unique attempt before every transport invocation, fail closed on ledger denial, persist cooldown, classify errors. License verification pending; do not vendor yet.

Aider test source: https://github.com/Aider-AI/aider/blob/9453f6c05a82a66343d5066bedb66e7aa9429ee3/tests/basic/test_repomap.py ; tests cover refresh, identifiers, excluded files, multilingual fixtures and golden output. Adaptation: content-based invalidation, strict token bounds, path isolation. Blob and license verification pending.

LiteLLM source provenance unresolved; do not copy until pinned fetch succeeds.

All blueprint implementations and tests are pending unless evidence says otherwise.
