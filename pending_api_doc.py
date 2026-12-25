"""Opt-in restricted API queue from the owner's pinned Pending Task Doc."""
import json,hashlib
from approved_scope import authorize
from restricted_api import admit
from oauth_transport import private_read
PENDING='1ym66IeMsgikDvExAK6smGlDmnb6uiAhbQ3ZM--rTq1g'
def row_from_text(raw):
    if not raw or not raw.strip(): return None
    if len(raw.encode())>16000: raise ValueError('document size')
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result: raise ValueError('duplicate key')
            result[k]=v
        return result
    task=json.loads(raw,object_pairs_hook=unique)
    if type(task) is not dict or task.get('branch')!='recovery/hw-5ecc585': raise ValueError('branch scope')
    approval={k:task[k] for k in ('repository','branch','commit','suite','files')}
    approval.update(task_sha256=hashlib.sha256(json.dumps(task,sort_keys=True,separators=(',',':')).encode()).hexdigest(),disclosure=True,delivery=False)
    row=dict(lane='free-api',repository=task['repository'],files=task['files'],task=task,approval=approval,priority=100,dependencies=[])
    authorize(task,approval); admit(row)
    return row
def cycle(p,q,approved,store):
    from contextlib import closing
    from backlog_feeder import feed_approved
    if store.ids['pending']!=PENDING: raise ValueError('document identity')
    raw=store.pending()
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
