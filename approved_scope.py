import json,hashlib,sqlite3,datetime,re
from contextlib import closing
def authorize(task,approval):
    if set(task)!={'task_id','nonce','revision','repository','branch','commit','files','suite','objective'}: raise ValueError('schema')
    for k in ('task_id','nonce'):
        if not isinstance(task[k],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',task[k]): raise ValueError('identity')
    if type(task['revision']) is not int or task['revision']<1: raise ValueError('revision')
    if task['branch'] in ('main','master') or not re.fullmatch(r'[0-9a-f]{40}',task['commit']): raise ValueError('ref')
    for k in ('repository','branch','commit','suite'):
        if task[k]!=approval[k]: raise ValueError('approval mismatch')
    if not isinstance(task['files'],list) or not task['files'] or len(set(task['files']))!=len(task['files']) or not set(task['files'])<=set(approval['files']): raise ValueError('files')
    if not isinstance(task['objective'],str) or not 1<=len(task['objective'])<=2000: raise ValueError('objective')
    if approval['task_sha256']!=hashlib.sha256(json.dumps(task,sort_keys=True,separators=(',',':')).encode()).hexdigest(): raise ValueError('task not approved')
def reserve(db,identity):
    day=datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS ai22 (identity TEXT PRIMARY KEY,day TEXT NOT NULL)')
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM ai22 WHERE identity=?',(identity,)).fetchone() or c.execute('SELECT COUNT(*) FROM ai22 WHERE day=?',(day,)).fetchone()[0]>=2:
            c.rollback(); return False
        c.execute('INSERT INTO ai22 VALUES (?,?)',(identity,day)); c.commit(); return True
