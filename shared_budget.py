import sqlite3
from contextlib import closing

def reserve(db,identity,*,daily_limit=2):
    if type(daily_limit) is not int or not 1<=daily_limit<=500: raise ValueError('daily limit')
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
        c.execute('INSERT INTO ai22 VALUES (?,?)',(identity,day))
        c.commit(); return True
