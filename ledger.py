"""Durable local SQLite ledger; interrupted work is quarantined, never retried automatically."""
import sqlite3, json, hashlib, secrets, os
from pathlib import Path
import re

def installation_identity():
    # Explicit opt-in: machine-id alone is not proof of an installation.
    # Operator must provision a unique persistent identifier outside the ledger.
    value=os.environ.get('HYBRID_INSTALLATION_ID','')
    if not re.fullmatch(r'[0-9a-f]{64}',value): return None
    try:
        machine=Path('/etc/machine-id').read_text().strip()
        if not re.fullmatch(r'[0-9a-f]{32}',machine): return None
        if os.stat('/proc/self/ns/pid').st_ino != os.stat('/proc/1/ns/pid').st_ino: return None
    except OSError: return None
    return hashlib.sha256((machine+':'+value).encode()).hexdigest()


def owner_identity(pid):
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    ns=os.stat('/proc/self/ns/pid').st_ino
    stat=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
    return boot,ns,pid,stat[19]

from contextlib import closing
from contracts import validate_task
from shared_budget import MAX_DAILY_CALLS

class Ledger:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as c:
            c.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT, nonce TEXT, digest TEXT NOT NULL, token TEXT NOT NULL, state TEXT NOT NULL, checkpoint TEXT, PRIMARY KEY(id,nonce))")
    def recover_abandoned(self):
        # Previous boots require explicitly provisioned installation identity.
        boot,ns,_,_=owner_identity(os.getpid())
        host=installation_identity()
        with closing(self.connect()) as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('CREATE TABLE IF NOT EXISTS task_owners (id TEXT, nonce TEXT, boot TEXT, ns INTEGER, pid INTEGER, started TEXT, PRIMARY KEY(id,nonce))')
            c.execute('CREATE TABLE IF NOT EXISTS task_installations (id TEXT, nonce TEXT, host TEXT NOT NULL, PRIMARY KEY(id,nonce))')
            rows=c.execute("SELECT o.id,o.nonce,o.pid,o.started,o.boot,o.ns,i.host FROM task_owners o JOIN tasks t USING(id,nonce) LEFT JOIN task_installations i USING(id,nonce) WHERE t.state='RESERVED'").fetchall()
            count=0
            for id,nonce,pid,started,old_boot,old_ns,old_host in rows:
                if old_host is not None and old_host!=host: continue
                if old_boot!=boot:
                    if host is None or old_host!=host: continue
                    dead=True
                else:
                    if old_ns!=ns: continue
                    try:
                        dead=owner_identity(pid)[3]!=started
                    except FileNotFoundError:
                        dead=True
                    except (OSError,ValueError,IndexError):
                        continue
                if dead:
                    count+=c.execute("UPDATE tasks SET state='INTERRUPTED' WHERE id=? AND nonce=? AND state='RESERVED'",(id,nonce)).rowcount
            c.commit()
            return count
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
        if limit is None: limit=2 if ai else 10
        validate_task(task)
        if type(limit) is not int or not 1<=limit<=(MAX_DAILY_CALLS if ai else 10): raise ValueError('budget limit')
        digest=hashlib.sha256(json.dumps(task,sort_keys=True).encode()).hexdigest()
        token=secrets.token_hex(16)
        owner=owner_identity(os.getpid())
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
            if (ai and (used[0] if used else 0)+anchored>=min(limit,MAX_DAILY_CALLS)) or (used and not 0<=used[0]<limit):
                c.rollback()
                return None
            c.execute(f'INSERT INTO {table} VALUES (?,1) ON CONFLICT(day) DO UPDATE SET used=used+1',(day,))
            c.execute("INSERT INTO tasks VALUES (?,?,?,?,?,NULL)",(task['task_id'],task['nonce'],digest,token,'RESERVED'))
            c.execute('CREATE TABLE IF NOT EXISTS task_owners (id TEXT, nonce TEXT, boot TEXT, ns INTEGER, pid INTEGER, started TEXT, PRIMARY KEY(id,nonce))')
            c.execute('INSERT INTO task_owners VALUES (?,?,?,?,?,?)',(task['task_id'],task['nonce'],*owner))
            host=installation_identity()
            if host is not None:
                c.execute('CREATE TABLE IF NOT EXISTS task_installations (id TEXT, nonce TEXT, host TEXT NOT NULL, PRIMARY KEY(id,nonce))')
                c.execute('INSERT INTO task_installations VALUES (?,?,?)',(task['task_id'],task['nonce'],host))
            c.commit()
            return token
