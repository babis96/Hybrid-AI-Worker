import sqlite3,json,secrets
from contextlib import closing
class Backlog:
    def __init__(self,path):
        self.path=path
        with closing(self.connect()) as c:
            c.execute("CREATE TABLE IF NOT EXISTS backlog(id TEXT PRIMARY KEY, payload TEXT NOT NULL, priority INTEGER NOT NULL, deps TEXT NOT NULL, state TEXT NOT NULL, token TEXT, result TEXT)")
    def connect(self):
        c=sqlite3.connect(self.path,timeout=10,isolation_level=None)
        c.execute('PRAGMA synchronous=FULL')
        return c
    def add(self,id,payload,priority=0,deps=()):
        if not isinstance(id,str) or not id or len(id)>100 or type(priority) is not int or len(set(deps))!=len(deps) or id in deps: raise ValueError('invalid task')
        raw=json.dumps(payload,sort_keys=True,allow_nan=False)
        if len(raw.encode())>65536: raise ValueError('payload size')
        with closing(self.connect()) as c:
            c.execute('BEGIN IMMEDIATE')
            if any(not c.execute('SELECT 1 FROM backlog WHERE id=?',(d,)).fetchone() for d in deps): raise ValueError('unknown dependency')
            depraw=json.dumps(list(deps))
            existing=c.execute('SELECT payload,priority,deps FROM backlog WHERE id=?',(id,)).fetchone()
            if existing:
                if existing!=(raw,priority,depraw): raise ValueError('task identity conflict')
                c.commit(); return
            c.execute("INSERT INTO backlog VALUES(?,?,?,?,'PENDING',NULL,NULL)",(id,raw,priority,depraw))
            c.commit()
    def claim(self):
        with closing(self.connect()) as c:
            c.execute('BEGIN IMMEDIATE')
            rows=c.execute("SELECT id,payload,deps FROM backlog WHERE state='PENDING' ORDER BY priority DESC,id").fetchall()
            for id,raw,deps in rows:
                if all(c.execute('SELECT state FROM backlog WHERE id=?',(d,)).fetchone()==('PASS',) for d in json.loads(deps)):
                    token=secrets.token_hex(16)
                    c.execute("UPDATE backlog SET state='RUNNING',token=? WHERE id=?",(token,id))
                    c.commit(); return id,json.loads(raw),token
            c.commit(); return None
    def finish(self,id,token,result):
        if result.get('status') not in ('PASS','FAIL'): raise ValueError('invalid result')
        raw=json.dumps(result,sort_keys=True,allow_nan=False)
        if len(raw.encode())>65536: raise ValueError('result size')
        with closing(self.connect()) as c:
            return c.execute("UPDATE backlog SET state=?,result=? WHERE id=? AND token=? AND state='RUNNING'",(result['status'],raw,id,token)).rowcount==1

    def interrupted(self):
        with closing(self.connect()) as c:
            return [r[0] for r in c.execute("SELECT id FROM backlog WHERE state='RUNNING' ORDER BY id")]
    def quarantine(self,id,reason="recovery_unconfirmed"):
        from worker_diagnostics import CODES
        if reason not in CODES: raise ValueError('invalid interruption reason')
        with closing(self.connect()) as c:
            result=json.dumps({'status':'INTERRUPTED','reason':reason},sort_keys=True)
            return c.execute("UPDATE backlog SET state='INTERRUPTED',token=NULL,result=? WHERE id=? AND state='RUNNING'",(result,id)).rowcount==1

    def checkpoint(self,id,token,stage):
        if stage not in ('PREPARED','ACCEPTANCE','ADVERSARIAL'): raise ValueError('stage')
        with closing(self.connect()) as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('CREATE TABLE IF NOT EXISTS stages (id TEXT,stage TEXT,PRIMARY KEY(id,stage))')
            if not c.execute("SELECT 1 FROM backlog WHERE id=? AND token=? AND state='RUNNING'",(id,token)).fetchone(): raise ValueError('reservation lost')
            c.execute('INSERT INTO stages VALUES (?,?)',(id,stage))
            c.commit()
    def completed(self):
        with closing(self.connect()) as c:
            return [(id,json.loads(raw)) for id,raw in c.execute("SELECT id,result FROM backlog WHERE state IN ('PASS','FAIL') ORDER BY id")]
