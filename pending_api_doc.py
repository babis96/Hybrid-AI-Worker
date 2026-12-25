"""Opt-in restricted API queue from the owner's pinned Pending Task Doc."""
import json,hashlib
from approved_scope import authorize
from restricted_api import admit
from oauth_transport import private_read
PENDING='1ym66IeMsgikDvExAK6smGlDmnb6uiAhbQ3ZM--rTq1g'
def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError('duplicate key')
        result[k]=v
    return result

def row_from_text(raw):
    if not raw or not raw.strip(): return None
    if len(raw.encode())>16000: raise ValueError('document size')
    task=json.loads(raw,object_pairs_hook=_unique)
    if type(task) is not dict or task.get('branch')!='recovery/hw-5ecc585': raise ValueError('branch scope')
    approval={k:task[k] for k in ('repository','branch','commit','suite','files')}
    approval.update(task_sha256=hashlib.sha256(json.dumps(task,sort_keys=True,separators=(',',':')).encode()).hexdigest(),disclosure=True,delivery=False)
    row=dict(lane='free-api',repository=task['repository'],files=task['files'],task=task,approval=approval,priority=100,dependencies=[])
    authorize(task,approval); admit(row)
    return row
def publish_states(q,store):
    from contextlib import closing
    with closing(q.connect()) as c:
        rows=c.execute("SELECT id,payload,state,result FROM backlog ORDER BY id").fetchall()
    for id,payload,state,result in rows:
        row=json.loads(payload)
        if row.get('lane')!='free-api': continue
        nonce=row['task']['nonce']
        event={'id':id,'nonce':nonce,'state':state,'owner':'API Worker'}
        if result is not None:
            event['result_sha256']=hashlib.sha256(result.encode()).hexdigest()
        marker='HW_QUEUE_STATE:'+id+'::'+nonce+'::'+state
        store.ensure_line('log',marker,marker+' '+json.dumps(event,sort_keys=True))

def cycle(p,q,approved,store):
    from contextlib import closing
    from backlog_feeder import feed_approved
    if store.ids['pending']!=PENDING: raise ValueError('document identity')
    raw=store.pending()
    if not raw:
        if hasattr(store,'read'): publish_states(q,store)
        return
    if raw.lstrip().startswith('['):
        tasks=json.loads(raw,object_pairs_hook=_unique)
        rows=[row_from_text(json.dumps(task)) for task in tasks]
        ids=[row['task']['task_id'] for row in rows]
        if len(set(ids))!=len(ids): raise ValueError('duplicate task identity')
        for id,row in zip(ids,rows):
            approved(id,row)
        with closing(q.connect()) as c:
            for id,row in zip(ids,rows):
                existing=c.execute('SELECT payload FROM backlog WHERE id=?',(id,)).fetchone()
                if existing and json.loads(existing[0])!=row: raise ValueError('task identity conflict')
        for id,row in zip(ids,rows):
            q.add_task(id,row,row['priority'],row['dependencies'])
        # Keep the document until every task has a durable terminal result.
        with closing(q.connect()) as c:
            states=[c.execute('SELECT state FROM backlog WHERE id=?',(id,)).fetchone()[0] for id in ids]
        for id,row,state in zip(ids,rows,states):
            if state in ('PASS','FAIL','INTERRUPTED'):
                marker='HW_API_RESULT:'+id+'::'+row['task']['nonce']
                store.ensure_line('log',marker,marker+' '+state)
        if all(state in ('PASS','FAIL','INTERRUPTED') for state in states):
            store.clear_if_equal(raw)
        return
    row=row_from_text(raw)
    if row is None: return
    id=row['task']['task_id']
    approved(id,row)
    with closing(q.connect()) as c:
        existing=c.execute('SELECT state,payload FROM backlog WHERE id=?',(id,)).fetchone()
    if existing:
        if json.loads(existing[1])!=row: raise ValueError('task identity conflict')
        if existing[0] in ('PASS','FAIL','INTERRUPTED'):
            marker='HW_API_RESULT:'+id+'::'+row['task']['nonce']
            store.ensure_line('log',marker,marker+' '+existing[0])
            store.clear_if_equal(raw)
        return
    feed_approved(q,[row],approved,lambda *_:True)
