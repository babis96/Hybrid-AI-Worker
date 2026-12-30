import json,secrets
from contextlib import closing
from backlog import Backlog
import worker_control as control
LANES=('scheduled','free-api')
class ParallelBacklog(Backlog):
    def __init__(self, path):
        super().__init__(path)
        control.initialize(path)
    def add_task(self,id,payload,priority=0,deps=()):
        if payload.get('lane') not in LANES or not isinstance(payload.get('repository'),str) or not payload['repository']: raise ValueError('lane or repository')
        files=payload.get('files')
        if not isinstance(files,list) or not files or any(not isinstance(p,str) or not p or p.startswith('/') or any(x in ('','.','..','.git') for x in p.split('/')) for p in files) or len(set(files))!=len(files): raise ValueError('paths')
        self.add(id,payload,priority,deps)
    def claim_lane(self,lane):
        if lane not in LANES: raise ValueError('lane')
        with closing(self.connect()) as c:
            c.execute('BEGIN IMMEDIATE')
            if control.state_in(c)['dispatch_paused']: return None
            active=[json.loads(r[0]) for r in c.execute("SELECT payload FROM backlog WHERE state IN ('RUNNING','INTERRUPTED')")]
            if any(a.get('lane')==lane for a in active): return None
            for id,raw,deps in c.execute("SELECT id,payload,deps FROM backlog WHERE state='PENDING' ORDER BY " + control.priority_order_sql()).fetchall():
                p=json.loads(raw)
                if p.get('lane')!=lane or not control.claim_allowed(c,p): continue
                if any(a.get('repository')==p['repository'] and set(a.get('files',[])) & set(p['files']) for a in active): continue
                if not all(c.execute('SELECT state FROM backlog WHERE id=?',(d,)).fetchone()==('PASS',) for d in json.loads(deps)): continue
                token=secrets.token_hex(16)
                c.execute("UPDATE backlog SET state='RUNNING',token=? WHERE id=?",(token,id))
                c.commit()
                return id,p,token
            c.commit()
            return None
    def claim(self):
        raise ValueError('explicit provider lane required')
