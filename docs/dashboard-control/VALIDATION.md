# Offline validation

The following checks passed in the development workspace on 2026-12-30.

| Suite | Result |
| --- | --- |
| Worker, routing, self-development, usage and canary regressions | 88 tests passed |
| Installer helper and rollback tests | 4 tests passed |
| Dashboard and control HTTP tests | 21 tests passed |
| Dashboard JavaScript logic | Passed |
| Control JavaScript syntax | Passed |

The tests use temporary databases, local Git fixtures and mocked providers or systemd operations. The installer will repeat its selected offline checks against the clean pinned checkout and perform a read-only check on the actual host before switching services.

No provider inference or live WSL service restart was performed in the development workspace. The WSL installation and live service health checks remain pending.
