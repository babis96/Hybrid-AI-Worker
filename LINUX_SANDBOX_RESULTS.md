# Linux sandbox verification

Tested commit: 9d6d2001a40c72b27a905afcde520782d2a6dcbc.
User-supplied Ubuntu output: WSL2 kernel 6.18.58.1, /usr/bin/bwrap, Node v22.22.1, Landlock ABI 7, Seccomp 0 and NoNewPrivs 0 in diagnostic process. Targeted tests 2/2 in 0.167s; full regression 284/284 in 14.593s; no skips reported.
Live probes passed for /etc/passwd read denial, /work write denial, subprocess denial and selected credential environment names. Network adversarial tests, resource limits, Landlock enforcement, seccomp enforcement, production backend integration and deployment remain outstanding. No private source reproduced.
