# Paced provider canaries

The standalone scanner uses the existing runtime's model registry, smoke
certifier, quota ledger and cooldowns. It does not change the service or
clear limits. It is pinned to runtime commit
`03e2c0055b764f2dd6cb4ba20460e91a4bf8bd25`.

The default is a read-only admission preview. `--run` explicitly permits
at most one dispatched smoke request per selected model. A pre-dispatch
quota rejection can be checked again without sending a request. Only rolling
minute limits are waited out. Daily limits, account and model cooldowns,
and requests that cannot fit a limit are reported immediately.

`--wait-budget` bounds accumulated sleeping in seconds, up to 1800.
Provider requests take additional time. Concurrent worker requests may
change admission between the preview and the atomic reservation.
Existing local free-only attestations and quotas still apply. They do not
independently verify the provider's billing settings. A passing synthetic
canary does not certify the complete worker workflow.

Run the offline tests from the repository root with
`python3 -B -m unittest -v test_paced_canaries`.
