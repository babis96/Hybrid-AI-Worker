# API admission diagnostic

`diagnose_api_admission.py --runtime PATH` reads the installed runtime's
validated model registry and a read-only snapshot of its migrated ledger.
It sends no inference requests and does not change the service or reserve quota.
The installed runtime must be trusted because the diagnostic imports its
configuration and model validation code.

The report mirrors the local checks for one synthetic request from
`certify_models.py`. It identifies provider and model cooldowns, account group
conflicts, provider limits and shared limits. It does not expose keys, account
identifiers, request bodies or reservation identities.

`LOCAL_READY` means the snapshot did not identify a local limit for that
synthetic request. Concurrent work and reconciliation can change the decision.
It does not establish remote access, response quality or billing status.
The older smoke test's `INVALID` result does not preserve the raw response, so
this diagnostic cannot determine the exact reason for that past failure.

Use `python3 -B diagnose_api_admission.py --events-only` for the latest five
recorded OpenRouter and Cloudflare events each. This mode does not load the
runtime or credentials. Event categories are deliberately limited.
`http_auth` groups HTTP 401, 402 and 403, and `network` may include exceptions
from the older smoke test. Event times can be compared with the cooldown, but
the ledger does not establish which event set the cooldown.

Run the offline tests in the root of the branch with
`python3 -B -m unittest -v test_diagnose_api_admission`.
