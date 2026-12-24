import json,sqlite3,hashlib
from contextlib import closing
from generic_generator import unique
from generic_executor import execute
def deliver(store,db,inventory,policy,*,approved_digest):
    raw=store.pending()
    if not raw: return None
    if len(raw.encode())>262144: raise ValueError('task size')
    digest=hashlib.sha256(raw.encode()).hexdigest()
    if digest!=approved_digest: raise ValueError('approval digest')
    e=json.loads(raw,object_pairs_hook=unique)
    if set(e)!={'scope','task','patch'} or e['scope']!='synthetic-generic': raise ValueError('scope')
    from task_policy import plan,validate_patch
    p=plan(e['task'],inventory,policy)
    validate_patch(p,e['patch'],inventory)
    t=e['task']; marker='HW_RESULT:'+t['task_id']+'::'+t['nonce']
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS generic_delivery(marker TEXT PRIMARY KEY,digest TEXT,state TEXT,result TEXT)')
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT digest,state,result FROM generic_delivery WHERE marker=?',(marker,)).fetchone()
        if row:
            if row[0]!=digest or row[1]!='COMPLETE': raise ValueError('conflict or interrupted execution')
            result=json.loads(row[2]); c.commit()
        else:
            c.execute('INSERT INTO generic_delivery VALUES(?,?,?,NULL)',(marker,digest,'RESERVED')); c.commit()
            try:
                result=execute(t,inventory,policy,e['patch'],approved=True)
            except Exception:
                c.execute('UPDATE generic_delivery SET state=? WHERE marker=?',('FAILED',marker)); c.commit(); raise
            result.update(task_id=t['task_id'],nonce=t['nonce'],revision=t['revision'])
            c.execute('UPDATE generic_delivery SET state=?,result=? WHERE marker=?',('COMPLETE',json.dumps(result,sort_keys=True),marker)); c.commit()
    store.ensure_line('inbox',marker,marker+' '+json.dumps(result,sort_keys=True))
    store.ensure_line('log',marker,marker+' '+result['status'])
    store.clear_if_equal(raw)
    return result
