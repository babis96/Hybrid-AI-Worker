"""Migrate historical provider accounting once, then use the shared ledger.

The old worker must be stopped before switching versions. Old enrollment/smoke
scripts must not be used after migration. Legacy databases are retained.
"""
import sqlite3
from contextlib import closing


TABLES = {
    "reservations": ("identity", "provider", "account_group", "model", "created", "tokens", "units"),
    "account_groups": ("provider", "account_group"),
    "cooldowns": ("provider", "until"),
    "model_health": ("provider", "model", "ok", "failed", "until"),
}


def merge_table(dst, src, table, columns):
    names = ",".join(columns)
    key_count = 2 if table == "model_health" else 1
    for row in src.execute("SELECT " + names + " FROM " + table):
        keys = columns[:key_count]
        where = " AND ".join(k + "=?" for k in keys)
        prior = dst.execute("SELECT " + names + " FROM " + table + " WHERE " + where,
                            row[:key_count]).fetchone()
        if prior is None:
            dst.execute("INSERT INTO " + table + " (" + names + ") VALUES (" +
                        ",".join("?" for _ in columns) + ")", row)
        elif table == "cooldowns":
            dst.execute("UPDATE cooldowns SET until=MAX(until,?) WHERE provider=?", (row[1], row[0]))
        elif table == "model_health":
            dst.execute("UPDATE model_health SET ok=MAX(ok,?),failed=MAX(failed,?),until=MAX(until,?) "
                        "WHERE provider=? AND model=?", (*row[2:], *row[:2]))
        elif prior != row:
            raise ValueError("conflicting " + table + " history")


def open_budget(p):
    from multi_models import Budget
    path = p / "ledger.db"
    budget = Budget(path)
    with closing(sqlite3.connect(path, timeout=30, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS worker_migrations (name TEXT PRIMARY KEY)")
        if db.execute("SELECT 1 FROM worker_migrations WHERE name='provider-ledger-v1'").fetchone():
            db.commit()
            return budget
        legacy = p / "multi-model-quota.db"
        if legacy.exists():
            with closing(sqlite3.connect(legacy.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as old:
                old.execute("BEGIN")
                for table, columns in TABLES.items():
                    merge_table(db, old, table, columns)
                old.rollback()
        db.execute("INSERT INTO worker_migrations VALUES ('provider-ledger-v1')")
        db.commit()
    return budget


def export_legacy(p):
    """After stopping the new service, preserve reservations before a rollback."""
    from multi_models import Budget
    path = p / "ledger.db"
    if not path.exists():
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True,
                                 timeout=30, isolation_level=None)) as src:
        src.execute("BEGIN IMMEDIATE")
        exists = src.execute("SELECT 1 FROM sqlite_master WHERE name='worker_migrations'").fetchone()
        if not exists or not src.execute(
                "SELECT 1 FROM worker_migrations WHERE name='provider-ledger-v1'").fetchone():
            src.rollback()
            return
        legacy = p / "multi-model-quota.db"
        Budget(legacy)
        with closing(sqlite3.connect(legacy, timeout=30, isolation_level=None)) as dst:
            dst.execute("BEGIN IMMEDIATE")
            for table, columns in TABLES.items():
                merge_table(dst, src, table, columns)
            dst.commit()
        src.execute("DELETE FROM worker_migrations WHERE name='provider-ledger-v1'")
        src.commit()


def health_path(p):
    """Select the migrated ledger without creating or changing any database."""
    path = p / "ledger.db"
    if path.exists():
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='worker_migrations'").fetchone()
            if exists and db.execute("SELECT 1 FROM worker_migrations WHERE name='provider-ledger-v1'").fetchone():
                return path
    return p / "multi-model-quota.db"
