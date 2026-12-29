# Design-bound self-development

## Scope

This implementation advances HW-TB-005, HW-TB-019, HW-TB-058, HW-TB-059, HW-TB-060, HW-TB-063 and HW-TB-081. It provides a bounded integration of the existing self-development worker with the design backlog. It does not certify all 128 design tasks or deploy a runtime.

## Worker flow

When self-development is enabled, the existing service reads its reviewed executable catalog and checks each entry against the pinned design binding. The binding contains a design ID and a SHA-256 of the canonical catalog entry. The design must have author-reviewed status. Unknown entries are excluded, changed bound entries fail admission, and dependencies must already be bound.

The existing queue, free-provider eligibility, quota reservation, sandbox, candidate generation, fresh verification and local feature-ref promotion remain in use. Both admission and execution check the binding. The worker can propose and verify changes only to the existing allowlisted targets. It cannot change the verifier, binding table, design backlog, deployed checkout or main through that allowlist. The catalog is unchanged by this commit.

Design binding is enabled by default when self-development is enabled. The existing private configuration can explicitly set `self_design_enabled` to false for legacy behavior. New bindings require review and a new pinned runtime revision. A design review alone never grants execution permission. The executable catalog and its existing validation remain authoritative.

## Verification

The verifier no longer imports the candidate-editable task policy for its scope check. It requires an exact positive test count, integer zero exit, process-reported provenance, a SHA-256 output digest and empty failure/error lists. Contradictory skip, cancellation and TODO fields reject PASS. A fresh runner invocation is still required. Process-reported evidence cannot guarantee resistance to a hostile test process. Independent host-level verification remains necessary.

The targeted offline run executed 34 tests, including synthetic provider responses, actual temporary Git commits through the existing self-development flow, rejection of unbound tasks, malformed evidence and quota regressions. All passed. Seven pinned catalog bindings were checked against the public catalog. The test log SHA-256 was `e4d268935078a090488ef6702f9e1ebc24c9a047efeca092fe0f8c51d79cb91b`. This was a targeted local run using a reconstructed source subset. The full repository suite, real bubblewrap isolation, live provider inference and WSL installation were not verified.

## Deployment and next work

Review this feature branch and run the complete pinned regression and target-host preflight before installation. Preserve existing queue, quota and local feature history. Do not treat this commit as a host installation or an execution receipt. Future catalog additions need their own reviewed binding and independent contract. Continue with HW-TB-029 quota reconciliation and HW-TB-051 sandbox validation. Keep private credentials and task material on the authorized host.
