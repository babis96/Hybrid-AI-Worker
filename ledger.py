"""Durable local SQLite ledger; interrupted work is quarantined, never retried automatically."""
import sqlite3, json, hashlib, secrets, time
from contextlib import closing
from contracts import validate_task
from shared_budget import MAX_DAILY_CALLS

class Ledger:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as c:
            c.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT, nonce TEXT, digest TEXT NOT NULL, token TEXT NOT NULL, state TEXT NOT NULL, checkpoint TEXT, PRIMARY KEY(id,nonce))")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5,isolation_level=None)
        c.execute("PRAGMA synchronous=FULL")
        return c
    def reserve(self,task):
        return self.reserve_budget(task)

    def transition(self,task,token,state,checkpoint):
        validate_task(task)
        if state not in ('RESERVED','COMPLETE','FAILED','INTERRUPTED'): raise ValueError('invalid state')
        payload=json.dumps(checkpoint,allow_nan=False)
        if len(payload.encode())>32768: raise ValueError('checkpoint limit')
        digest=hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()
        with closing(self.connect()) as c:
            cur=c.execute("UPDATE tasks SET state=?,checkpoint=? WHERE id=? AND nonce=? AND digest=? AND token=? AND state='RESERVED'",(state,payload,task['task_id'],task['nonce'],digest,token))
            return cur.rowcount==1
    def read(self,task):
        validate_task(task)
        with closing(self.connect()) as c:
            row=c.execute("SELECT state,checkpoint,digest FROM tasks WHERE id=? AND nonce=?",(task['task_id'],task['nonce'])).fetchone()
        return None if row is None else (row[0],json.loads(row[1]) if row[1] else None)

    def reserve_budget(self,task,limit=None,*,ai=False):
        validate_task(task)
        if limit is None: limit=MAX_DAILY_CALLS if ai else 10
        if type(limit) is not int or not 1<=limit<=(MAX_DAILY_CALLS if ai else 10): raise ValueError('budget limit')
        digest=hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()
        token=secrets.token_hex(16)
        with closing(self.connect()) as c:
            c.execute("CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, used INTEGER NOT NULL)")
            c.execute('CREATE TABLE IF NOT EXISTS synthetic_budget (day TEXT PRIMARY KEY, used INTEGER NOT NULL)')
            c.execute("BEGIN IMMEDIATE")
            day=c.execute("SELECT date('now')").fetchone()[0]
            row=c.execute("SELECT digest FROM tasks WHERE id=? AND nonce=?",(task['task_id'],task['nonce'])).fetchone()
            if row:
                c.rollback()
                if row[0]!=digest: raise ValueError('identity conflict')
                return None
            table='budget' if ai else 'synthetic_budget'
            used=c.execute(f'SELECT used FROM {table} WHERE day=?',(day,)).fetchone()
            c.execute('CREATE TABLE IF NOT EXISTS ai22 (identity TEXT PRIMARY KEY,day TEXT NOT NULL)')
            anchored=c.execute('SELECT COUNT(*) FROM ai22 WHERE day=?',(day,)).fetchone()[0]
            if (ai and ((used and used[0]<0) or (used[0] if used else 0)+anchored>=min(limit,MAX_DAILY_CALLS))) or (used and not 0<=used[0]<limit):
                c.rollback()
                return None
            if ai:
                c.execute('CREATE TABLE IF NOT EXISTS api_rate (identity TEXT PRIMARY KEY, ts REAL NOT NULL, tokens INTEGER NOT NULL)')
                now=time.time()
                n,tokens=c.execute('SELECT COUNT(*),COALESCE(SUM(tokens),0) FROM api_rate WHERE ts>?',(now-60,)).fetchone()
                if n>=15 or tokens+250000>250000:
                    c.rollback()
                    return None
                c.execute('INSERT INTO api_rate VALUES (?,?,?)',('ledger:'+token,now,250000))
            c.execute(f'INSERT INTO {table} VALUES (?,1) ON CONFLICT(day) DO UPDATE SET used=used+1',(day,))
            c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,NULL)",(task['task_id'],task['nonce'],digest,token,'RESERVED'))
            c.commit()
            return token
