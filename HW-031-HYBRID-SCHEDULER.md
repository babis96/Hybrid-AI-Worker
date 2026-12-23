# HW-031 Cross-application scheduler

Goal: independently certify ChatGPT Scheduled Tasks, Gemini Scheduled Actions and free API producers using a common private document transport. No assumption of scheduled connector availability.

1. Dedicated synthetic trial document: task identity, nonce, revision, objective, bounded source, source digest, allowed paths and test contract. No secrets.
2. Producer reads task and writes candidate envelope with identity, source digest, producer label, patch and attempt. Producer claims are not trusted evidence. No direct private repository writes.
3. Local consumer validates exact approved identity, digest and scope, reserves attempt atomically, runs mandatory acceptance/adversarial tests, checkpoints and publishes feedback. No API billing or network inside test sandbox.
4. Scheduled producer reads feedback and proposes a second candidate only when explicitly permitted. Cap two attempts. Reject duplicate candidates and stale revisions.
5. First ChatGPT scheduled trial must show actual scheduled run timestamp, independent document readback, generated candidate and actual test output. If connector unavailable, record BLOCKED rather than simulated success. Public CI only for generic synthetic fixtures, never private workloads.
6. Local scheduler: separately opt-in bounded invocation, exclusive lock, no permanent daemon until approved. Computer must be awake. Validate crash fencing and stop control before activation.
7. Gemini scheduled trial follows same contract. No claim that a scheduler can access connectors until observed.

Current baseline: 169 worker tests passed; three real offline private jobs passed; scheduled AI producer paths unverified. HW-030 repair integration remains incomplete. Progress percentages are estimates, not test coverage.
