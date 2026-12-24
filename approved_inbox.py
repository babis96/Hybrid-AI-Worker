import json,hashlib,sqlite3,re
from contextlib import closing
def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def receive(raw,registry,db,execute):
    if len(raw.encode())>4096: raise ValueError('size')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    p=json.loads(raw,object_pairs_hook=unique)
    if type(p) is not dict or set(p)!={'task_id','nonce','revision','source_sha256','replacement'}: raise ValueError('shape')
    if any(type(p[k]) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',p[k]) for k in ('task_id','nonce')): raise ValueError('identity')
    if type(p['revision']) is not int or p['revision']<1 or type(p['replacement']) is not str or len(p['replacement'])>512: raise ValueError('payload')
    identity=p['task_id']+'::'+p['nonce']
    a=registry[identity]
    if any(p[k]!=a[k] for k in ('task_id','nonce','revision','source_sha256')): raise ValueError('approval')
    if hashlib.sha256(a['source'].encode()).hexdigest()!=a['source_sha256']: raise ValueError('source digest')
    digest=hashlib.sha256(canonical(p).encode()).hexdigest()
    with closing(sqlite3.connect(db,timeout=10)) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS receipts(identity TEXT PRIMARY KEY,digest TEXT,state TEXT,result TEXT)')
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT digest,state,result FROM receipts WHERE identity=?',(identity,)).fetchone()
        if row:
            if row[0]!=digest or row[1]!='COMPLETE': raise ValueError('conflict or interrupted receipt')
            return json.loads(row[2])
        c.execute('INSERT INTO receipts VALUES(?,?,?,NULL)',(identity,digest,'RESERVED'))
    result=execute(a,p)
    if type(result) is not dict or result.get('status') not in ('PASS','FAIL'): raise ValueError('result')
    encoded=canonical(result)
    if len(encoded)>65536: raise ValueError('result size')
    with closing(sqlite3.connect(db)) as c, c:
        c.execute("UPDATE receipts SET state='COMPLETE',result=? WHERE identity=? AND digest=? AND state='RESERVED'",(encoded,identity,digest))
    return result
