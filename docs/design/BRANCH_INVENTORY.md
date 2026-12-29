# HW-TB-002 — Branch inventory

Snapshot against planning base `8efa59924494fc3cdb9311d35afa05cb472d7439`. Each row compares the listed SHA as GitHub compare base to the planning SHA as head. Ahead means the planning SHA has additional commits. Diverged means both sides have unique commits. Counts are GitHub comparison results, not proof of deployed versions. Branches may move after this snapshot.

| Branch | Pinned SHA | Relationship | Planning ahead | Planning behind | Changed files reported |
|---|---|---|---:|---:|---:|
| diagnostics/self-development-20261229 | `8fb7c345cb52e65f15195aeb1e74d2c53ab61c39` | diverged | 15 | 2 | 59 |
| fix/groq-curl-transport-20261229 | `b290da8e1a0ee88549b7acc07219291dd175d091` | ahead | 4 | 0 | 43 |
| fix/private-storage-runtime-20261229 | `6e573811ea79001a569db4a54e9a3c822ed9334a` | ahead | 17 | 0 | 68 |
| fix/wal-self-repair2-20261229 | `0ec4da8c45321729794bc6401e3651d6741fd1c2` | ahead | 13 | 0 | 53 |
| fix/wal-self-repair-20261229 | `eaa551d337aed1585393b3183cf56f6c1278f7ab` | ahead | 14 | 0 | 57 |
| implementation/autonomous-24x7 | `26dd0f9f15b9067041cbd268fa94abfd83f92ca9` | ahead | 21 | 0 | 72 |
| implementation/execution-engine | `faf93b4a7074331b7eafe6dcb4c4dc02ab4f54fa` | diverged | 150 | 2 | 130 |
| implementation/free-ai-resource-engine | `f7e5806ac600d8422052d5f212e7c2054668e7c7` | ahead | 27 | 0 | 76 |
| implementation/hw-direct-upgrade-20261229 | `8efa59924494fc3cdb9311d35afa05cb472d7439` | identical | 0 | 0 | 0 |
| implementation/hw-free-multi-expansion-20261229 | `cbdfadc1b0560341ecaec5c68c7432a1874decd5` | ahead | 2 | 0 | 29 |
| implementation/hw-multi-model-free-20261229 | `bd1fdea2da6680e823e87160f584018c517ac4b5` | ahead | 10 | 0 | 47 |
| implementation/hw-persistent-scheduled-batches-20261229 | `b16f9eb965bf8d9b79413ac78eb0b3f1bc9bb639` | ahead | 1 | 0 | 9 |
| implementation/hw-self-development-build-20261229 | `18ba190ec3ec495aab3fe86f08ca1a0cba01e99f` | ahead | 15 | 0 | 59 |
| implementation/hw-self-development-catalog | `505821ebb8b52e34300e661a9554a670922e3d75` | diverged | 15 | 2 | 59 |
| implementation/hw-self-development-catalog-expansion-20261229 | `eb57a9561216ef6141394e63d475303ce1e07975` | diverged | 15 | 5 | 59 |
| implementation/parallel-providers | `7c3f86e945a5fdfaae51f406a8884177ffc7fa32` | ahead | 29 | 0 | 76 |
| implementation/worker-status | `d29895ef2b33586a2954151fc314c9a3cb6d4037` | diverged | 29 | 7 | 76 |
| integration/hw24-atomic-admission | `6bea71f570a2604310c766aacec067b048c6aae1` | diverged | 21 | 11 | 72 |
| main | `12eb0d8404bc0b8870d96c21f3fdb232c91afc66` | diverged | 150 | 3 | 130 |
| recovery/hw-5ecc585 | `e4ce4bd11d5a27ec48c1d9b59b801f8dd576fd0e` | diverged | 89 | 269 | 104 |

The scheduled-batch branch is an ancestor of the planning base. The self-development catalog branch is divergent. Do not merge the catalog branch wholesale into the runtime. Compare the catalog and independent test blobs against the installed feature ref, validate append-only history, and port only reviewed assignments through the existing catalog path. The diagnostics and execution-engine histories also diverge. No merge or deployment was performed.

The companion JSON contains GitHub's reported changed paths for each comparison. GitHub may cap file lists. A non-truncated response is still a comparison of commits, not a local working tree audit. Before consolidation, compare complete trees and run the appropriate regression matrix.
