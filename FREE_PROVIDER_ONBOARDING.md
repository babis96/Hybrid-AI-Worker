# Local enrollment of additional free providers

Run bulk_enroll_free.py using the installed multi-model runtime on the worker
machine. The script preserves Gemini and other providers not being changed.
It prompts for each provider, reads new keys without echo, and stores them only
in the worker's private configuration directory. No keys go to GitHub or the
shared Log. Existing private key files are reused.

The user must have a valid key and confirm free usage and disabled billing for
each selected account. Catalog access is not proof of free inference. No paid
plan, credit purchase, account creation or model download is performed.

| Provider | Requirements |
| --- | --- |
| Groq | Free organization, API key, smallest applicable model limits |
| OpenRouter | API key, selected :free text models, zero-price routing |
| NVIDIA | Build key and verified free development endpoints |
| Cloudflare | Workers Free account, account ID, AI token, verified worst-case neurons per call |
| Ollama | Existing loopback server, installed local models, cloud disabled |
| Cohere | Only explicit free production rights; trial keys are not eligible for continuous production |

Enter limits in one line, for example rpm=5 rpd=20 tpm=250000. This is an
example, not an account entitlement. Optional tpd=N input=N output=N tighten
local caps. Cloudflare also requires units=N, a verified worst-case neuron
bound covering the displayed maximum input and output for every selected
model. Its local budget is capped at 8,000 neurons/day. If the bound cannot be
verified, skip Cloudflare. The script clamps the pre-existing global limits
to 15 requests/minute and 450 requests/day. Existing usage by other apps can
still consume provider quota.

The default OpenRouter and Ollama profiles are local conservative caps. Review
them before confirmation. Model eligibility expires after 30 days. Re-enrollment
replaces that provider's selection and keeps the others. If more than 300
models would be registered, validation stops before writing.

Optionally type TEST at the end for one synthetic, quota-accounted inference
per newly enrolled provider. A smoke PASS verifies the requested synthetic
edit and response shape. It does not certify every model or a worker task.
The running worker reads the registry dynamically. Real task certification
continues through the existing independent tests and HW_SELF_RESULT log.
