"""Design candidate: mandatory admission before one transport attempt."""
from shared_budget import reserve

class AdmissionDenied(RuntimeError):
    pass

def dispatch_once(db, quota, provider, attempt_id, transport, *, daily_limit, token_bound, units=1):
    if quota is None or not isinstance(provider, str) or not provider or not isinstance(attempt_id, str) or not attempt_id.strip():
        raise AdmissionDenied("missing admission parameters")
    try:
        allowed = reserve(db, attempt_id, daily_limit=daily_limit, token_bound=token_bound,
                          provider_quota=quota, provider=provider, provider_units=units)
    except Exception as exc:
        raise AdmissionDenied("ledger unavailable") from exc
    if allowed is not True:
        raise AdmissionDenied("reservation denied")
    return transport()
