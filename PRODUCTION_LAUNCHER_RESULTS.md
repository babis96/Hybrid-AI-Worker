# Integrated kernel launcher

Tested 631ea8d3d71ff41921f6294bb9251ff650d06b2f on user WSL. Kernel tests 2/2 (0.078s), nine sandbox flags true, sandbox tests 2/2 (0.217s), full regression 286/286 (18.486s), no skips reported.
Independent inherited-policy tests, least-privilege review and mandatory admission remain outstanding. Seccomp is a denylist; existing probes do not independently distinguish all enforcement layers. No production activation.
