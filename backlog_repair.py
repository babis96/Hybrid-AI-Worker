import hashlib,json
from repair_cycle import repair
from task_policy import plan,validate_patch
from quality_gate import evaluate
def execute(task,inv,policy,propose,acceptance,adversarial,db,approved=False):
    if approved is not True: raise ValueError('approval')
    baseline=evaluate(inv,acceptance,adversarial)
    if baseline['status']!='FAIL': raise ValueError('baseline must fail')
    p=plan(task,inv,policy)
    seen=set()
    def run(t,patch):
        key=hashlib.sha256(json.dumps(patch,sort_keys=True).encode()).hexdigest()
        if key in seen: raise ValueError('duplicate candidate')
        seen.add(key)
        staged=dict(inv); staged.update(validate_patch(p,patch,inv))
        result=evaluate(staged,acceptance,adversarial)
        return {'status':result['status'],'exit_code':0 if result['status']=='PASS' else 1,'executed':2}
    result=repair(task,inv,policy,propose,run,db,approved=True,max_attempts=2)
    if result['status']=='PASS':
        staged=dict(inv); staged.update(validate_patch(p,result['patch'],inv))
        final=evaluate(staged,acceptance,adversarial)
        if final['status']!='PASS': raise ValueError('replay validation failed')
        return dict(result,baseline=baseline,checks=final['checks'])
    return {'status':'FAIL','baseline':baseline,'attempt':result['attempt']}
