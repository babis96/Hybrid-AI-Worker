from approved_scope import authorize
from anchored_provider import propose
from pinned_inventory import inventory
from dispatcher import dispatch
def execute(task,approval,root,db,provider,runner,free_confirmed=False):
    authorize(task,approval)
    inv=inventory(root,task['commit'],task['files'],approval['files'])
    history=[]; seen=[]
    for attempt in (1,2):
        edits=propose(task,approval,root,db,lambda payload:provider(payload,history[:]),attempt,free_confirmed)
        if edits in seen: return {'status':'FAIL','reason':'repeated patch','attempts':history}
        seen.append(edits)
        envelope={k:task[k] for k in ('task_id','nonce','revision','suite')}
        envelope['edits']=edits
        result=dispatch(envelope,inv,{task['suite']:set(task['files'])},{task['suite']:runner})
        history.append({'status':result['status'],'attempt':attempt,'exit_code':result['result'].get('exit_code')})
        if result['status']=='PASS': return dict(result,edits=edits,attempts=history)
    return dict(result,edits=edits,attempts=history)
