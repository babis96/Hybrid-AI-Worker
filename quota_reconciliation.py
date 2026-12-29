"""Reconcile legacy reservations before using the shared multi-provider ledger."""
import datetime
import hashlib
import re
import sqlite3
import time
from contextlib import closing

LEGACY_TICKET = re.compile(r"HW-SD-[0-9]{3,6}::(gemini|groq|openrouter)::[0-9]+")


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=20)


def day(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date().isoformat()


def reconcile(p, models, now=None):
    """Run after open_budget and before any inference. No provider calls are made."""
    now = time.time() if now is None else now
    groups = {}
    for model in models:
        groups.setdefault(model["provider"], []).append(model)
    legacy = p / "provider-quota.db"
    free = []
    if legacy.exists():
        with closing(readonly(legacy)) as src:
            if src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='free_reservations'").fetchone():
                free = src.execute("SELECT provider,identity,units,created FROM free_reservations WHERE created>?",
                                   (now - 86400,)).fetchall()
    with closing(sqlite3.connect(p / "ledger.db", timeout=30, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            db.execute("CREATE TABLE IF NOT EXISTS ai22 (identity TEXT PRIMARY KEY, day TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS api_rate "
                       "(identity TEXT PRIMARY KEY, ts REAL NOT NULL, tokens INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, used INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS account_groups (provider TEXT PRIMARY KEY, account_group TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS reservations (identity TEXT PRIMARY KEY, "
                       "provider TEXT NOT NULL, account_group TEXT NOT NULL, model TEXT NOT NULL, "
                       "created REAL NOT NULL, tokens INTEGER NOT NULL, units INTEGER NOT NULL)")

            def shared(identity, ts, tokens):
                if not isinstance(identity, str) or not 1 <= len(identity) <= 256:
                    raise ValueError("Invalid historical identity")
                if not isinstance(ts, (int, float)) or not 0 < ts <= now + 60:
                    raise ValueError("Invalid historical timestamp")
                tokens = tokens if type(tokens) is int and 0 < tokens <= 250000 else 250000
                db.execute("INSERT OR IGNORE INTO ai22 VALUES (?,?)", (identity, day(ts)))
                db.execute("INSERT INTO api_rate VALUES (?,?,?) ON CONFLICT(identity) DO UPDATE SET "
                           "ts=MAX(ts,excluded.ts),tokens=MAX(tokens,excluded.tokens)",
                           (identity, ts, tokens))

            def attributed(provider, identity, ts, tokens, units, shared_count=True):
                choices = groups.get(provider, [])
                names = {m["group"] for m in choices}
                if len(names) != 1:
                    raise ValueError("Legacy provider account cannot be attributed safely")
                tokens = tokens if type(tokens) is int and 0 < tokens <= 250000 else 250000
                group = next(iter(names))
                db.execute("INSERT OR IGNORE INTO account_groups VALUES (?,?)", (provider, group))
                if db.execute("SELECT account_group FROM account_groups WHERE provider=?", (provider,)).fetchone() != (group,):
                    raise ValueError("Historical account group changed")
                prior = db.execute("SELECT provider,account_group,created,tokens,units FROM reservations WHERE identity=?",
                                   (identity,)).fetchone()
                if prior:
                    if prior[:2] != (provider, group):
                        raise ValueError("Historical reservation conflict")
                    if not isinstance(ts, (int, float)) or not 0 < ts <= now + 60:
                        raise ValueError("Invalid historical timestamp")
                    db.execute("UPDATE reservations SET created=MAX(created,?),tokens=MAX(tokens,?),units=MAX(units,?) "
                               "WHERE identity=?", (ts, tokens,
                                                   units if type(units) is int and units > 0 else 1, identity))
                    if shared_count:
                        shared(identity, ts, tokens)
                    return
                units = max([units if type(units) is int and units > 0 else 1] +
                            [m["units_per_call"] for m in choices])
                db.execute("INSERT INTO reservations VALUES (?,?,?,?,?,?,?)",
                           (identity, provider, group, "legacy-unattributed-model", ts, tokens, units))
                if shared_count:
                    shared(identity, ts, tokens)

            # Older multi-model runtimes reserved the provider and shared limits separately.
            rows = db.execute("SELECT identity,created,tokens,provider,account_group,model FROM reservations WHERE created>?",
                              (now - 86400,)).fetchall()
            for identity, ts, tokens, provider, group, model in rows:
                configured = {m["group"] for m in groups.get(provider, [])}
                if configured and configured != {group}:
                    raise ValueError("Historical account group changed")
                db.execute("INSERT OR IGNORE INTO account_groups VALUES (?,?)", (provider, group))
                if db.execute("SELECT account_group FROM account_groups WHERE provider=?", (provider,)).fetchone() != (group,):
                    raise ValueError("Historical account group changed")
                if model != "legacy-unattributed-model" or not identity.startswith("legacy-unknown::"):
                    shared(identity, ts, tokens)

            if models:
                if db.execute("SELECT 1 FROM budget WHERE day>=date(?, 'unixepoch','-1 day') AND used>0 LIMIT 1",
                              (now,)).fetchone():
                    raise ValueError("Legacy aggregate usage needs account reconciliation")
                for provider, identity, units, ts in free:
                    rate = db.execute("SELECT tokens FROM api_rate WHERE identity=?", (identity,)).fetchone()
                    attributed(provider, identity, ts, rate[0] if rate else 250000, units)
                pending = db.execute(
                    "SELECT a.identity,r.ts,r.tokens FROM ai22 a "
                    "LEFT JOIN reservations p ON p.identity=a.identity "
                    "LEFT JOIN api_rate r ON r.identity=a.identity "
                    "WHERE p.identity IS NULL AND a.day>=date(?, 'unixepoch','-1 day')",
                    (now,)).fetchall()
                for identity, ts, tokens in pending:
                    match = LEGACY_TICKET.fullmatch(identity)
                    # A missing timestamp is conservatively retained for another 24 hours.
                    ts = ts if ts is not None else now
                    if match:
                        attributed(match.group(1), identity, ts, tokens, 1)
                    else:
                        # Unknown legacy requests count once globally and against every
                        # configured provider. Never guess which account was used.
                        shared(identity, ts, tokens)
                        digest = hashlib.sha256(identity.encode()).hexdigest()
                        for provider in groups:
                            synthetic = "legacy-unknown::" + digest + "::" + provider
                            attributed(provider, synthetic, ts, tokens, 1, shared_count=False)
            db.commit()
        except Exception:
            db.rollback()
            raise


def prepare(p, cfg):
    from multi_models import load
    from unified_budget import open_budget
    open_budget(p)
    reconcile(p, load(p, cfg))


def reserve_gemini(p, identity, tokens, daily_limit):
    """Reserve the fixed legacy Gemini endpoint against its attested account."""
    import json
    from multi_models import load
    from oauth_transport import private_read
    from unified_budget import open_budget

    cfg = json.loads(private_read(p / "service-config.json"))
    models = load(p, cfg)
    choices = [m for m in models if m["provider"] == "gemini"
               and m["model"] == "gemini-3.1-flash-lite"]
    if len(choices) != 1:
        return False
    budget = open_budget(p)
    reconcile(p, models)
    return budget.reserve(choices[0], identity, tokens, shared=True, daily_limit=daily_limit)
