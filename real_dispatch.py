from qa_multi_suites import evaluate_suite
from approved_scope import authorize
from anchored_provider import propose
from pinned_inventory import inventory
from dispatcher import dispatch
from adversarial_budget import ADVERSARIAL
from acceptance_budget import CHECKS
from quality_gate import evaluate
from node_acceptance import run as acceptance
SAFE_CASES = ('oversized response blocks subsequent empty response','within budget remains allowed','oversized response blocked','exact exhaustion permits empty response','zero budget permits empty response','exact exhaustion blocks positive response and subsequent empty response')
def failure_class(result):
    if result.get('status')=='PASS': return 'passed'
    if result.get('status')!='FAIL': return 'unknown'
    checks=result.get('checks')
    if isinstance(checks,dict) and checks:
        failed=[v for v in checks.values() if isinstance(v,dict) and v.get('status')=='FAIL']
        if not failed or any(v.get('exit_code')!=1 for v in failed): return 'infrastructure_or_unknown'
        return 'assertion_failure'
    return 'assertion_failure' if type(result.get('exit_code')) is int and result['exit_code']==1 else 'infrastructure_or_unknown'

def execute(task,approval,root,db,provider,runner,free_confirmed=False,daily_limit=2):
    authorize(task,approval)
    inv=inventory(root,task['commit'],task['files'],approval['files'])
    if task['suite']=='node-budget':
        def runner(staged):
            gate=evaluate(staged,lambda s:acceptance(s,CHECKS,3),lambda s:acceptance(s,ADVERSARIAL,6))
            return dict(gate['checks']['adversarial'],status=gate['status'],checks=gate['checks'])
    elif task['suite'] in ('node-privacy','node-permission','node-pricing'):
        def runner(staged):
            return evaluate_suite(staged,task['suite'])
    history=[]; seen=[]
    for attempt in (1,2):
        edits=propose(task,approval,root,db,lambda payload:provider(payload,history[:]),attempt,free_confirmed,daily_limit)
        if edits in seen: return {'status':'FAIL','reason':'repeated patch','attempts':history}
        seen.append(edits)
        envelope={k:task[k] for k in ('task_id','nonce','revision','suite')}
        envelope['edits']=edits
        result=dispatch(envelope,inv,{task['suite']:set(task['files'])},{task['suite']:runner})
        history.append({'status':result['status'],'attempt':attempt,'exit_code':result['result'].get('exit_code')})
        if task['suite']=='node-budget':
            history[-1]['failed_cases']=[name for name in SAFE_CASES if name in result['result'].get('failed_assertions',[])]
        if result['status']=='PASS': return dict(result,edits=edits,attempts=history)
        category=failure_class(result['result'])
        if category!='assertion_failure': return dict(result,edits=edits,attempts=history,failure_class=category)
    
    return dict(result,edits=edits,attempts=history,failure_class='assertion_failure',repair_exhausted=True)
