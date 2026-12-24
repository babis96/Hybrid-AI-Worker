"""Transport-independent single pending document cycle. Private adapter required."""
import json
from contracts import validate_task
from cycle import cycle

def document_cycle(store, ledger, send):
    raw=store.pending()
    if raw is None: return {'status':'IDLE'}
    if type(raw) is not str or len(raw.encode())>16384: raise ValueError('pending size')
    e=json.loads(raw)
    if type(e) is not dict or e.get('scope')!='synthetic': raise ValueError('scope')
    t=e['task']; validate_task(t)
    marker='HW_RESULT:'+t['task_id']+'::'+t['nonce']
    def receive(payload):
        r=json.loads(payload)
        if any(r[k]!=t[k] for k in ('task_id','nonce','revision')): raise ValueError('identity')
        if r['outcome']['status'] not in ('PROPOSED','REJECTED','TIMEOUT','FAILED'): raise ValueError('status')
        for channel,line in [('inbox',marker+' '+payload),('log',marker+' '+r['outcome']['status'])]:
            store.ensure_line(channel,marker,line)
        store.clear_if_equal(raw)
    return cycle(raw,ledger,send,receive)
