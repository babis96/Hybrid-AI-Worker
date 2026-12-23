from approved_scope import authorize
from anchored_provider import propose
from pinned_inventory import inventory
from dispatcher import dispatch
from adversarial_budget import ADVERSARIAL
from node_acceptance import run as acceptance
SAFE_CASES = ('oversized response blocks subsequent empty response','within budget remains allowed','oversized response blocked','exact exhaustion permits empty response','zero budget permits empty response','exact exhaustion blocks positive response and subsequent empty response')
def execute(task,approval,root,db,provider,runner,free_confirmed=False):
    authorize(task,approval)
    inv=inventory(root,task['commit'],task['files'],approval['files'])
    if task['suite']=='node-budget':
        runner=lambda staged:acceptance(staged,ADVERSARIAL,6)
    history=[]; seen=[]
    for attempt in (1,2):
        edits=propose(task,approval,root,db,lambda payload:provider(payload,history[:]),attempt,free_confirmed)
        if edits in seen: return {'status':'FAIL','reason':'repeated patch','attempts':history}
        seen.append(edits)
        envelope={k:task[k] for k in ('task_id','nonce','revision','suite')}
        envelope['edits']=edits
        result=dispatch(envelope,inv,{task['suite']:set(task['files'])},{task['suite']:runner})
        history.append({'status':result['status'],'attempt':attempt,'exit_code':result['result'].get('exit_code')})
        if task['suite']=='node-budget':
            history[-1]['failed_cases']=[name for name in SAFE_CASES if name in result['result'].get('failed_assertions',[])]
        if result['status']=='PASS': return dict(result,edits=edits,attempts=history)
    return dict(result,edits=edits,attempts=history)
