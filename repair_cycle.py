import json,hashlib,sqlite3
from contextlib import closing
from task_policy import plan,validate_patch
def repair(task,inventory,policy,propose,run,db,*,approved=False,max_attempts=2):
    if approved is not True or type(max_attempts) is not int or not 1<=max_attempts<=3: raise ValueError('approval or limit')
    p=plan(task,inventory,policy)
    def canonical(value):
        if isinstance(value,(set,frozenset)): return sorted(value)
        raise TypeError('unsupported policy')
    digest=hashlib.sha256(json.dumps({'plan':p,'limit':max_attempts,'inventory':{k:hashlib.sha256(v).hexdigest() for k,v in inventory.items()},'policy':policy},sort_keys=True,default=canonical,allow_nan=False).encode()).hexdigest()
    identity=task['task_id']+'::'+task['nonce']
    feedback=None
    with closing(sqlite3.connect(db)) as c:
        c.execute('CREATE TABLE IF NOT EXISTS repairs(identity TEXT,attempt INTEGER,digest TEXT,state TEXT,result TEXT,PRIMARY KEY(identity,attempt))')
        for attempt in range(1,max_attempts+1):
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT digest,state,result FROM repairs WHERE identity=? AND attempt=?',(identity,attempt)).fetchone()
            if row:
                if row[0]!=digest or row[1]!='COMPLETE': raise ValueError('checkpoint conflict or interrupted')
                result=json.loads(row[2]); c.commit()
            else:
                c.execute('INSERT INTO repairs VALUES(?,?,?,?,NULL)',(identity,attempt,digest,'RESERVED')); c.commit()
                patch=propose(task,feedback)
                validate_patch(p,patch,inventory)
                result=run(task,patch)
                if result.get('status') not in ('PASS','FAIL'): raise ValueError('invalid result')
                result={'status':result['status'],'attempt':attempt,'patch':patch,'executed':result.get('executed'),'exit_code':result.get('exit_code')}
                c.execute('UPDATE repairs SET state=?,result=? WHERE identity=? AND attempt=?',('COMPLETE',json.dumps(result,sort_keys=True),identity,attempt)); c.commit()
            if result['status']=='PASS': return result
            feedback={k:result[k] for k in ('status','executed','exit_code')}
        return result
