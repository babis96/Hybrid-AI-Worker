# Design-bound catalog lineage

This change addresses catalog loading and contract integrity for HW-TB-009
and HW-TB-081. It is an incremental implementation.

The runtime and catalog can have different Git histories after their common
ancestor. On first refresh, the worker checks the catalog changes from their
unique common ancestor, preserves the installed catalog prefix and compares
existing test bytes. It checks SHA-256 pins for each design-bound contract
before admission and execution. Later refreshes must descend from the
previously accepted catalog and preserve its entries and tests.

The pins in `self_design_contracts.json` cover the reviewed contracts at
catalog commit `eb57a9561216ef6141394e63d475303ce1e07975`. A new bound
contract requires a reviewed pin in the runtime.

## Offline evidence

The combined local regression suite passed 64 tests with network access
disabled. A local Git fixture also loaded all seven actual public catalog
specs and their pinned contract hashes. The original ancestry check rejected
the divergent fixture. On the public runtime source at
`243c5eb37684d141c36cfbbefac1d82a949e9b88`, the seven catalog contracts
ran 19 tests with 7 failures and 1 error. This source snapshot does not contain
all previously reported worker changes.

## Deployment boundary

No WSL installation, worker execution or provider inference was verified.
An existing local worker ref must still descend from the configured runtime
base, and queue receipts must agree with the worker ref. The worker stops on
a mismatch. This change does not rewrite, reset or migrate that ref or queue.
