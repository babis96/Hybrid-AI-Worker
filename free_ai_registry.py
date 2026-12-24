"""Offline provider admission and conservative rolling daily quotas."""
import json
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlparse

PROVIDERS = frozenset(("groq", "nvidia", "zai", "sambanova", "gemini", "openrouter", "cloudflare", "modelscope", "ovhcloud", "llm7", "opencode", "cohere", "kilo", "pollinations"))
FIELDS = frozenset(("id", "source", "enabled", "quota_hint", "unit", "verification", "authorized_paid"))

def load_registry(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result
    data = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    if type(data) is not dict or set(data) != {"schema_version", "default_policy", "providers"}:
        raise ValueError("invalid registry")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1 or data["default_policy"] != "deny" or type(data["providers"]) is not list:
        raise ValueError("invalid policy")
    result = {}
    for p in data["providers"]:
        if type(p) is not dict or set(p) != FIELDS:
            raise ValueError("invalid provider")
        name = p["id"]
        if type(name) is not str or name not in PROVIDERS or name in result:
            raise ValueError("unknown or duplicate provider")
        if type(p["source"]) is not str or urlparse(p["source"]).scheme != "https" or not urlparse(p["source"]).hostname:
            raise ValueError("invalid source")
        if type(p["enabled"]) is not bool or p["authorized_paid"] is not False:
            raise ValueError("invalid authorization")
        quota = p["quota_hint"]
        if quota is not None and (type(quota) is not int or not 0 < quota <= 1000000000):
            raise ValueError("invalid quota")
        if p["unit"] not in (None, "requests/day", "neurons/day") or (quota is None) != (p["unit"] is None):
            raise ValueError("invalid unit")
        if p["verification"] not in ("pending_revalidation", "verified_free"):
            raise ValueError("invalid verification")
        if p["enabled"] and (p["verification"] != "verified_free" or quota is None):
            raise ValueError("unverified activation")
        result[name] = p
    return result

class ProviderQuota:
    def __init__(self, database, registry_path, upstream_groups=None):
        self.database = str(database)
        self.registry_path = registry_path
        self.upstream_groups = dict(upstream_groups or {})
        for provider, group in self.upstream_groups.items():
            if provider not in PROVIDERS or type(group) is not str or not group:
                raise ValueError("invalid upstream group")
        with sqlite3.connect(self.database) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS upstream_config (id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL)")
            config = json.dumps(self.upstream_groups, sort_keys=True)
            db.execute("INSERT OR IGNORE INTO upstream_config VALUES (1, ?)", (config,))
            if db.execute("SELECT config FROM upstream_config WHERE id=1").fetchone()[0] != config:
                raise ValueError("incompatible upstream configuration")
            db.execute("CREATE TABLE IF NOT EXISTS free_reservations (provider TEXT NOT NULL, identity TEXT NOT NULL, units INTEGER NOT NULL CHECK(units > 0), created REAL NOT NULL, PRIMARY KEY(provider, identity))")
            db.execute("CREATE INDEX IF NOT EXISTS free_reservations_window ON free_reservations(provider, created)")

    def reserve(self, provider, identity, units=1):
        """Return True only for a new committed reservation; never refund."""
        if type(provider) is not str or type(identity) is not str or not identity.strip() or len(identity) > 256 or type(units) is not int or not 0 < units <= 1000000000:
            return False
        db = None
        try:
            registry = load_registry(self.registry_path)
            p = registry.get(provider)
            if not p or not p["enabled"] or p["verification"] != "verified_free":
                return False
            if p["unit"] == "requests/day" and units != 1:
                return False
            db = sqlite3.connect(self.database, timeout=10, isolation_level=None)
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT config FROM upstream_config WHERE id=1").fetchone()
            if not row or row[0] != json.dumps(self.upstream_groups, sort_keys=True):
                return False
            now = time.time()
            used = db.execute("SELECT COALESCE(SUM(units), 0) FROM free_reservations WHERE provider=? AND created>?", (provider, now - 86400)).fetchone()[0]
            if used + units > p["quota_hint"]:
                return False
            group = self.upstream_groups.get(provider)
            if group is not None:
                members = sorted(k for k, v in self.upstream_groups.items() if v == group)
                policies = [registry.get(k) for k in members]
                if any(not q or q["unit"] != p["unit"] or q["quota_hint"] is None for q in policies):
                    return False
                marks = ",".join("?" for _ in members)
                total = db.execute("SELECT COALESCE(SUM(units), 0) FROM free_reservations WHERE provider IN (" + marks + ") AND created>?", (*members, now - 86400)).fetchone()[0]
                if total + units > min(q["quota_hint"] for q in policies):
                    return False
                if db.execute("SELECT 1 FROM free_reservations WHERE provider IN (" + marks + ") AND identity=?", (*members, identity)).fetchone():
                    return False
            db.execute("INSERT INTO free_reservations VALUES (?, ?, ?, ?)", (provider, identity, units, now))
            db.commit()
            return True
        except (ValueError, TypeError, OSError, sqlite3.Error):
            return False
        finally:
            if db is not None:
                db.close()

    def admit(self, db, provider, identity, units=1):
        """Caller owns transaction and must roll back on denial or exception."""
        if not db.in_transaction:
            raise ValueError('transaction required')
        if type(provider) is not str or type(identity) is not str or not identity.strip() or len(identity) > 256 or type(units) is not int or not 0 < units <= 1000000000:
            return False
        registry = load_registry(self.registry_path)
        p = registry.get(provider)
        if not p or not p["enabled"] or p["verification"] != "verified_free":
            return False
        if p["unit"] == "requests/day" and units != 1:
            return False
        row = db.execute("SELECT config FROM upstream_config WHERE id=1").fetchone()
        if not row or row[0] != json.dumps(self.upstream_groups, sort_keys=True):
            return False
        now = time.time()
        used = db.execute("SELECT COALESCE(SUM(units), 0) FROM free_reservations WHERE provider=? AND created>?", (provider, now - 86400)).fetchone()[0]
        if used + units > p["quota_hint"]:
            return False
        group = self.upstream_groups.get(provider)
        if group is not None:
            members = sorted(k for k, v in self.upstream_groups.items() if v == group)
            policies = [registry.get(k) for k in members]
            if any(not q or q["unit"] != p["unit"] or q["quota_hint"] is None for q in policies):
                return False
            marks = ",".join("?" for _ in members)
            total = db.execute("SELECT COALESCE(SUM(units), 0) FROM free_reservations WHERE provider IN (" + marks + ") AND created>?", (*members, now - 86400)).fetchone()[0]
            if total + units > min(q["quota_hint"] for q in policies):
                return False
            if db.execute("SELECT 1 FROM free_reservations WHERE provider IN (" + marks + ") AND identity=?", (*members, identity)).fetchone():
                return False
        db.execute("INSERT INTO free_reservations VALUES (?, ?, ?, ?)", (provider, identity, units, now))
        return True
