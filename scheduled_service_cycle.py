"""Opt-in scheduled CP admission. Never overwrite an occupied document."""
import json,re
from contextlib import closing
from oauth_transport import private_read
from scheduled_doc import publish,receive,finalize

def cycle(store,p,q,rows):
    rows=list(rows)
    with closing(q.connect()) as c:
        states=dict(c.execute('SELECT id,state FROM backlog'))
    arm=p/'scheduled-doc-arm.json'
    if arm.exists():
        a=json.loads(private_read(arm))
        matches=[row for id,row in rows if id==a['id']]
        if len(matches)!=1: raise ValueError('active task not configured')
        row=matches[0]; id=a['id']
        if states.get(id) in ('PASS','FAIL'):
            finalize(store,p,row,{'status':states[id]})
            return 'FINALIZED'
    else:
        eligible=[(id,row) for id,row in rows if id not in states and all(states.get(d)=='PASS' for d in row.get('dependencies',[]))]
        if not eligible: return 'IDLE'
        id,row=eligible[0]
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',id): raise ValueError('task id')
    if not arm.exists() and (p/(id+'.proposal.json')).exists(): raise ValueError('stale proposal')
    a=publish(store,p,row)
    from scheduled_inbox import collect
    if not (p/(id+'.proposal.json')).exists(): collect(store,p,row,a)
    receipt=p/(id+'.scheduled-receipt.txt')
    if receipt.exists():
        receive(p,row,private_read(receipt))
    if (p/(id+'.proposal.json')).exists():
        q.add_task(id,row,priority=row.get('priority',0),deps=row.get('dependencies',[]))
        return 'ADMITTED'
    return 'WAITING'
