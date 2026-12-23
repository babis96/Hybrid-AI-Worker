"""Durable approval execution and idempotent private document delivery."""
import json,hashlib,sqlite3
from contextlib import closing
from approved_worktree import PATCH
def deliver(store,db,execute,allowed):
    raw=store.pending()
    if raw is None: return None
    if len(raw.encode())>16384: raise ValueError('size')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    e=json.loads(raw,object_pairs_hook=unique)
    if set(e)!={'scope','task_id','nonce','revision','repository','approval'} or e['scope']!='approved-worktree': raise ValueError('scope')
    import re
    if not all(isinstance(e[k],str) and re.fullmatch('[A-Za-z0-9_-]{1,80}',e[k]) for k in ('task_id','nonce')) or type(e['revision']) is not int or e['revision']<1: raise ValueError('identity')
    a=e['approval']
    if set(a)!={'branch','commit','blob_sha','patch','approved'} or a['approved'] is not True or a['patch']!=PATCH or (e['repository'],a['branch']) not in allowed: raise ValueError('approval')
    marker='HW_RESULT:'+e['task_id']+'::'+e['nonce']
    digest=hashlib.sha256(raw.encode()).hexdigest()
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS approvals (marker TEXT PRIMARY KEY,digest TEXT,state TEXT,result TEXT)')
        c.commit()
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT digest,state,result FROM approvals WHERE marker=?',(marker,)).fetchone()
        if row:
            if row[0]!=digest or row[1]!='COMPLETE': raise ValueError('conflict or interrupted execution; manual review')
            result=json.loads(row[2]); c.commit()
        else:
            c.execute('INSERT INTO approvals VALUES (?,?,?,NULL)',(marker,digest,'RESERVED')); c.commit()
            try:
                result=execute(e)
            except Exception:
                c.execute('UPDATE approvals SET state=? WHERE marker=?',('FAILED',marker)); c.commit(); raise
            result={**result,'task_id':e['task_id'],'nonce':e['nonce'],'revision':e['revision']}
            c.execute('UPDATE approvals SET state=?,result=? WHERE marker=?',('COMPLETE',json.dumps(result,sort_keys=True),marker)); c.commit()
    store.ensure_line('inbox',marker,marker+' '+json.dumps(result,sort_keys=True))
    store.ensure_line('log',marker,marker+' '+result['status'])
    store.clear_if_equal(raw)
    return result
