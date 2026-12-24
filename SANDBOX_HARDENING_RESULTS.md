# Sandbox hardening verification

Tested commit ddd05bc764da442d6bda60411512105319e39d8a. User Ubuntu output: prlimit available; eight probe flags true; 2/2 targeted tests in 0.167s; 284/284 regression in 17.954s, no skips reported.
CPU/output/wall probes currently accept generic ValueError and therefore do not independently establish the termination cause. Memory exhaustion, Landlock/seccomp enforcement, independent certification, production integration and private reuse execution remain outstanding. No production changes.
