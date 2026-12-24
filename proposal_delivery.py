"""Durable read-only proposal delivery, under the caller's exclusive cycle lock."""
import json,hashlib,sqlite3,re
from contextlib import closing
from github_proposal import propose
def deliver(store,db,fetch,allowed):
    raw=store.pending()
    if raw is None: return {'status':'IDLE'}
    if len(raw.encode())>16384: raise ValueError('size')
    t=json.loads(raw)
    for k in ('task_id','nonce'):
        if not isinstance(t[k],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',t[k]): raise ValueError('identity')
    if type(t['revision']) is not int or t['revision']<1: raise ValueError('revision')
    digest=hashlib.sha256(raw.encode()).hexdigest()
    key=(t['task_id'],t['nonce'])
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS proposals (id TEXT, nonce TEXT, digest TEXT, result TEXT, PRIMARY KEY(id,nonce))')
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT digest,result FROM proposals WHERE id=? AND nonce=?',key).fetchone()
        if row:
            if row[0]!=digest: raise ValueError('payload conflict')
            payload=row[1]
        else:
            payload=json.dumps(propose(t,fetch,allowed),sort_keys=True)
            c.execute('INSERT INTO proposals VALUES (?,?,?,?)',(*key,digest,payload))
        c.commit()
    marker='HW_RESULT:'+key[0]+'::'+key[1]
    store.ensure_line('inbox',marker,marker+' '+payload)
    store.ensure_line('log',marker,marker+' PROPOSED')
    store.clear_if_equal(raw)
    return json.loads(payload)
