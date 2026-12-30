"""Read-only, bounded aggregations for the local Hybrid Worker dashboard."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import math
import sqlite3

UTC = timezone.utc
DURATIONS = {"24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400, "all": None}
FORMATS = {"hour": "%Y-%m-%dT%H", "day": "%Y-%m-%d",
           "month": "%Y-%m", "year": "%Y"}


def floor_date(dt, unit):
    dt = dt.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    if unit == "hour":
        return dt
    dt = dt.replace(hour=0)
    if unit == "day":
        return dt
    dt = dt.replace(day=1)
    return dt if unit == "month" else dt.replace(month=1)


def advance(dt, unit):
    if unit == "hour":
        return dt + timedelta(hours=1)
    if unit == "day":
        return dt + timedelta(days=1)
    if unit == "month":
        return dt.replace(year=dt.year + (dt.month == 12), month=dt.month % 12 + 1)
    return dt.replace(year=dt.year + 1)


def read_series(config, now):
    """Read actual receipt totals. Empty intervals and missing counters stay distinct."""
    path = (config / "ledger.db").resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='usage_receipts'").fetchone():
            return {p: {"unit": "hour" if p == "24h" else "day", "buckets": []} for p in DURATIONS}
        first = db.execute("SELECT MIN(started) FROM usage_receipts WHERE started<=?", (now,)).fetchone()[0]
        if first is None:
            return {p: {"unit": "hour" if p == "24h" else "day", "buckets": []} for p in DURATIONS}
        result = {}
        for period, duration in DURATIONS.items():
            start = now - duration if duration else first
            unit = "hour" if period == "24h" else "day"
            if period == "all":
                first_dt = datetime.fromtimestamp(first, UTC)
                now_dt = datetime.fromtimestamp(now, UTC)
                months = (now_dt.year - first_dt.year) * 12 + now_dt.month - first_dt.month
                unit = "month" if months <= 24 else "year"
            fmt = FORMATS[unit]
            rows = db.execute(
                "SELECT strftime(?,started,'unixepoch'), COUNT(*), COUNT(total_tokens), SUM(total_tokens) "
                "FROM usage_receipts WHERE started>=? AND started<=? GROUP BY 1",
                (fmt, start, now)).fetchall()
            by_key = {key: (requests, known, tokens) for key, requests, known, tokens in rows if key}
            buckets = []
            cursor = floor_date(datetime.fromtimestamp(start, UTC), unit)
            end = floor_date(datetime.fromtimestamp(now, UTC), unit)
            while cursor <= end:
                key = cursor.strftime(fmt)
                requests, known, tokens = by_key.get(key, (0, 0, None))
                buckets.append({"start": cursor.timestamp(), "requests": requests,
                                "known": known, "tokens": tokens})
                cursor = advance(cursor, unit)
            result[period] = {"unit": unit, "buckets": buckets}
        return result


def provider_overview(models, selected):
    """Include configured providers and historical usage, without treating readiness as a PASS."""
    usage = {p["provider"]: p for p in selected.get("providers", [])}
    names = set(usage) | {m["provider"] for m in models}
    out = []
    for name in names:
        subset = [m for m in models if m["provider"] == name]
        stats = usage.get(name, {})
        last = max((m["last"] for m in subset if m.get("last")), key=lambda x: x[1], default=None)
        out.append({"provider": name, "models": len(subset),
                    "ready": sum(m["ready"] == "Έτοιμο τοπικά" for m in subset),
                    "requests": stats.get("requests", 0), "known": stats.get("known_total", 0),
                    "tokens": stats.get("tokens", {}).get("total_tokens"), "last": last})
    return sorted(out, key=lambda x: (-x["requests"], -x["ready"], x["provider"]))


def axis_max(value):
    """Return a readable positive scale and its tick step."""
    if value <= 0:
        return 4, 1
    raw = value / 4
    power = 10 ** math.floor(math.log10(raw))
    step = next(n * power for n in (1, 2, 2.5, 5, 10) if n * power >= raw)
    step = max(1, math.ceil(step))
    return math.ceil(value / step) * step, step
