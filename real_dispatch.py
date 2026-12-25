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
    if result.get('status') == 'PASS':
        return 'passed'
    if result.get('status') != 'FAIL':
        return 'unknown'
    checks = result.get('checks')
    if 'checks' in result and not isinstance(checks, dict):
        return 'infrastructure_or_unknown'
    if isinstance(checks, dict):
        if not checks:
            return 'infrastructure_or_unknown'
        is_valid = True
        has_fail = False
        for v in checks.values():
            if not isinstance(v, dict):
                is_valid = False
                break
            status = v.get('status')
            code = v.get('exit_code')
            if status == 'PASS':
                if not (type(code) is int and code == 0):
                    is_valid = False
                    break
            elif status == 'FAIL':
                if not (type(code) is int and code == 1):
                    is_valid = False
                    break
                has_fail = True
            else:
                is_valid = False
                break
        if is_valid and has_fail:
            return 'assertion_failure'
        return 'infrastructure_or_unknown'
    if type(result.get('exit_code')) is int and result.get('exit_code') == 1:
        return 'assertion_failure'
    return 'infrastructure_or_unknown'

def execute(task,approval,root,db,provider,runner,free_confirmed=False,daily_limit=2,*,regression=None,expected_checks=()):
    authorize(task,approval)
    inv=inventory(root,task['commit'],task['files'],approval['files'])
    if task['suite']=='node-budget':
        def runner(staged):
            gate=evaluate(staged,lambda s:acceptance(s,CHECKS,3),lambda s:acceptance(s,ADVERSARIAL,6))
            return dict(gate['checks']['adversarial'],status=gate['status'],checks=gate['checks'])
    elif task['suite'] in ('node-privacy','node-permission','node-pricing'):
        def runner(staged):
            return evaluate_suite(staged,task['suite'])
    from live_attempt_gate import Attempts, digest
    journal=Attempts(db)
    history=[]; seen=[]
    for attempt in (1,2):
        identity=digest([task,attempt])
        if not journal.start(identity): raise ValueError('attempt already consumed')
        stage='proposal'
        try:
            stage='proposal'
            edits=propose(task,approval,root,db,lambda payload:provider(payload,history[:]),attempt,free_confirmed,daily_limit)
            if digest(edits) in seen:
                journal.finish(identity,{'status':'FAIL','reason':'repeated patch'})
                return {'status':'FAIL','reason':'repeated patch','attempts':history+[{'attempt':attempt,'status':'FAIL','reason':'repeated patch'}]}
            seen.append(digest(edits))
            envelope={k:task[k] for k in ('task_id','nonce','revision','suite')}
            envelope['edits']=edits
            stage='evaluation'
            result=dispatch(envelope,inv,{task['suite']:set(task['files'])},{task['suite']:runner})
            if result['status']=='PASS':
                stage='certification'
                # No promotion without a separately configured trusted regression adapter.
                from live_attempt_gate import certify
                if regression is None or not expected_checks:
                    result=dict(result,status='FAIL',result={'status':'FAIL','reason':'independent regression unavailable'})
                else:
                    report=regression(task,approval,inv,edits)
                    if not certify(expected_checks,report,digest(edits)):
                        result=dict(result,status='FAIL',result={'status':'FAIL','reason':'independent regression rejected'})
                    else:
                        result=dict(result,regression=report)
            history.append({'status':result['status'],'attempt':attempt,'exit_code':result['result'].get('exit_code')})
            if task['suite']=='python-failure-class':
                from restricted_python_runner import cases
                checks=result['result'].get('checks',{})
                history[-1]['failed_cases']=[
                    {'case':i,'input':value,'expected':expected}
                    for i,(value,expected) in enumerate(cases(),1)
                    if checks.get(str(i),{}).get('status')=='FAIL']
                history[-1]['previous_edits']=edits
                history[-1]['instruction']='Correct the failed cases with a different patch against the original pinned source.'
            if task['suite']=='node-budget':
                history[-1]['failed_cases']=[name for name in SAFE_CASES if name in result['result'].get('failed_assertions',[])]
            journal.finish(identity,{'status':result['status'],'candidate_sha256':digest(edits),'evaluation':result['result']})
        except Exception as exc:
            reason='quota_rejected' if stage=='proposal' and type(exc) is ValueError and str(exc)=='budget' else stage+'_failed'
            evidence={'status':'FAIL','reason':reason,'attempt':attempt,'delivery':False}
            journal.finish(identity,evidence)
            return dict(evidence,attempts=history+[evidence.copy()])
        if result['status']=='PASS': return dict(result,edits=edits,attempts=history)
        category=failure_class(result['result'])
        if category!='assertion_failure': return dict(result,edits=edits,attempts=history,failure_class=category)
    
    return dict(result,edits=edits,attempts=history,failure_class='assertion_failure',repair_exhausted=True)
