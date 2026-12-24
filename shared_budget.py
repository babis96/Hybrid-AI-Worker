import sqlite3,time
from pathlib import Path
from contextlib import closing

MAX_DAILY_CALLS = 450

def reserve_rate(c,identity,token_bound):
    if type(token_bound) is not int or not 0<=token_bound<=250000: raise ValueError('token bound')
    c.execute('CREATE TABLE IF NOT EXISTS api_rate (identity TEXT PRIMARY KEY, ts REAL NOT NULL, tokens INTEGER NOT NULL)')
    now=time.time()
    n,tokens=c.execute('SELECT COUNT(*),COALESCE(SUM(tokens),0) FROM api_rate WHERE ts>?',(now-60,)).fetchone()
    if n>=15 or tokens+token_bound>250000: return False
    c.execute('INSERT INTO api_rate VALUES (?,?,?)',(identity,now,token_bound))
    return True

def reserve(db,identity,*,daily_limit=MAX_DAILY_CALLS,token_bound=0,provider_quota=None,provider=None,provider_units=1):
    if type(daily_limit) is not int or not 1<=daily_limit<=500: raise ValueError('daily limit')
    daily_limit = min(daily_limit, MAX_DAILY_CALLS)
    if type(token_bound) is not int or not 0<=token_bound<=250000: raise ValueError('token bound')
    with closing(sqlite3.connect(db,timeout=10)) as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('CREATE TABLE IF NOT EXISTS ai22 (identity TEXT PRIMARY KEY,day TEXT NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY,used INTEGER NOT NULL)')
        day=c.execute("SELECT date('now')").fetchone()[0]
        legacy=c.execute('SELECT used FROM budget WHERE day=?',(day,)).fetchone()
        used=legacy[0] if legacy else 0
        count=c.execute('SELECT COUNT(*) FROM ai22 WHERE day=?',(day,)).fetchone()[0]
        if used<0 or used+count>=daily_limit or c.execute('SELECT 1 FROM ai22 WHERE identity=?',(identity,)).fetchone():
            c.rollback(); return False
        if not reserve_rate(c,identity,token_bound):
            c.rollback(); return False
        if provider_quota is not None or provider is not None:
            try:
                admitted = (provider_quota is not None and provider is not None
                            and Path(provider_quota.database).resolve() == Path(db).resolve()
                            and provider_quota.admit(c,provider,identity,provider_units))
            except (ValueError, TypeError, OSError, sqlite3.Error):
                admitted = False
            if not admitted:
                c.rollback(); return False
        c.execute('INSERT INTO ai22 VALUES (?,?)',(identity,day))
        c.commit(); return True
