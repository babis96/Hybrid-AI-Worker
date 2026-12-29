# Hybrid Worker self-development

## Goal and boundaries

Develop the worker continuously from a durable backlog, using available free
inference capacity without paid fallback. Continuous operation means the local
service stays available and resumes work when capacity permits. It cannot
guarantee uninterrupted inference, unlimited quotas, or availability of every
provider. The host, network, credentials and provider quotas must be available.

## Control loop

1. The existing user systemd service owns the SQLite queue and shared ledger.
2. The installed, pinned build reads the append-only task catalog. Every task
   has an ID, one allowed source file, an independent test and dependencies.
3. Before inference, reserve the shared daily budget and any provider quota.
   The existing cap is 450 requests per UTC day. Reservations are not refunded.
4. Run the trusted baseline and require the specific expected failure. Ask an
   eligible model for a bounded, hash-anchored replacement of the one file.
5. Run the contract in the existing bubblewrap sandbox with no network, a
   read-only source tree and CPU, memory, output and wall-time limits. Reject
   skipped, incomplete or unexpected results.
6. On PASS, create a local Git commit on
   `implementation/hw-self-development` using compare-and-swap. Leave the
   service checkout and main unchanged. Record the result in the existing Log
   Doc. On failure, stop dependent tasks and retain evidence.
7. A ChatGPT scheduled check examines the Log, Pending and catalog branch. When
   preceding work has passed, it may append up to two independently tested
   contracts to the catalog branch. The worker fetches and validates the
   catalog at most every six hours. Old tasks and non-test files cannot change.

Capacity failures are deferred in the durable queue with exponential backoff
from 15 minutes to six hours. Each new inference attempt uses a new reservation
identity. Uncertain execution and failed contracts remain blocked for diagnosis.

The Log is the shared record. Pending remains the existing Gemini scheduling
queue. No second Google document or new external service is required. The
catalog is a machine-readable assignment manifest, not a second status log.

## Provider plan

| Provider | Current implementation | Requirements before use |
| --- | --- | --- |
| Gemini | Existing free-only transport | Existing key, confirmed free configuration, quota and shared reservation |
| Groq | Compatible transport implemented | Private key, enabled verified registry entry, expiring zero-cost attestation and quota |
| OpenRouter | Compatible transport implemented | Free model or free router, zero maximum prices, no provider fallback, verified quota and attestation |
| NVIDIA, SambaNova, Z.AI, Cloudflare | Candidates | Verify official current terms, hard zero-spend controls, units and model access; add and test dedicated adapters |
| Cohere, ModelScope, OVHcloud, LLM7, OpenCode, Kilo, Pollinations | Candidates | Verify availability and permitted free use, add dedicated adapters and quota evidence; otherwise leave disabled |
| Local models | Future option | Verify hardware, model license, resource limits and local-only endpoint |

No candidate is activated merely because it appears in the registry. Provider
limits can change and a subscription does not establish API billing status.
Missing or expired evidence, keys, exhausted quotas and billing uncertainty
deny admission. Some providers meter tokens or neurons rather than requests.
Those need dedicated accounting before activation. Never use paid fallback.

## Development stages

| Stage | Deliverable | Acceptance |
| --- | --- | --- |
| 1 | Queue and bounded self-development | Real local Git commits in fixture tests, strict baseline and candidate contracts, no main writes |
| 2 | Install on the existing WSL user service | Pinned clean checkout, valid private configuration, working sandbox, offline regressions and active service |
| 3 | First real tasks | HW-SD-001 duplicate reservation and HW-SD-002 SQLite WAL; actual sandbox and Log evidence |
| 4 | Scheduled replenishment | Only append validated contracts after preceding PASS, deduplicate IDs, preserve catalog history |
| 5 | Expand free providers | Verify official terms and account limits, implement isolated adapters, test 429, duplicate and shared-group accounting |
| 6 | Resilience | Exercise restarts, kill during each stage, reconciliation, disk-full and network failures; quarantine uncertain work |
| 7 | Controlled promotion | Independently review full regression and security evidence, then deploy a pinned feature commit with rollback |
| 8 | Sustained operation | Observe heartbeat, backlog, quota, provider health and results over multiple quota windows |

The first build does not automatically deploy generated code into the live
service or push local feature commits to the public repository. Promotion of
generated code requires independent review. Sandbox process output alone is
not independent proof against malicious test tampering. Extend trusted checks
before enabling automatic promotion.

## Operations and rollback

The installer verifies the current user service, existing free-only settings,
private key presence, idle queue and bubblewrap before changing anything.
It preserves a private configuration backup and uses a separate pinned
checkout and a systemd user override. If restart fails it restores the prior
configuration and removes its own override. Keep the backup until the new
service has completed real work. The installer does not create API keys or
enable other providers.

The first task uses synthetic source from this repository. Generated patches
remain in the local feature ref. The shared Log records minimal status and
commit identifiers, never secrets or private source. A local commit ID is not
proof that a remote repository contains the commit. The user can inspect the
local branch before promotion. Failures require diagnosis and a new scoped
contract or controlled retry; a service PID alone is not a PASS.
