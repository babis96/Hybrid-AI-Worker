import sqlite3,json,hashlib
from contextlib import closing
def deliver(store,db,task,execute):
    raw=json.dumps(task,sort_keys=True,separators=(',',':'))
    digest=hashlib.sha256(raw.encode()).hexdigest()
    marker='HW21_RESULT:'+task['task_id']+'::'+task['nonce']
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS dispatch21 (marker TEXT PRIMARY KEY,digest TEXT,state TEXT,result TEXT)')
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT digest,state,result FROM dispatch21 WHERE marker=?',(marker,)).fetchone()
        if row:
            if row[0]!=digest or row[1]!='COMPLETE': raise ValueError('conflict or interrupted execution')
            result=json.loads(row[2]); c.commit()
        else:
            c.execute('INSERT INTO dispatch21 VALUES (?,?,?,NULL)',(marker,digest,'RESERVED')); c.commit()
            result=execute(task)
            if result.get('status') not in ('PASS','FAIL'): raise ValueError('result')
            c.execute('UPDATE dispatch21 SET state=?,result=? WHERE marker=?',('COMPLETE',json.dumps(result,sort_keys=True),marker)); c.commit()
    store.ensure_line('inbox',marker,marker+' '+json.dumps(result,sort_keys=True))
    store.ensure_line('log',marker,marker+' '+result['status'])
    return result
