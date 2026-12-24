import hashlib,json
from pinned_inventory import inventory
from node_acceptance import run
from adversarial_budget import ADVERSARIAL
from acceptance_budget import CHECKS
PATH='lib/qbe-execution-gateway.mjs'
def task(root,commit):
    inv=inventory(root,commit,[PATH],[PATH])
    source=inv[PATH].decode()
    return dict(task_id='HW36-1',nonce='PRIVATE036',revision=1,commit=commit,path=PATH,source_sha256=hashlib.sha256(inv[PATH]).hexdigest(),source=source,objective='After exceeding the byte budget, block all subsequent requests. Preserve empty responses at exact exhaustion or initial zero budget until an actual exceedance.')
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError('duplicate key')
        out[k]=v
    return out
def validate(t,raw):
    if not isinstance(raw,str) or len(raw.encode())>4096 or not raw.startswith('HW36_PROPOSAL:'): raise ValueError('proposal bound')
    p=json.loads(raw.split(':',1)[1],object_pairs_hook=unique)
    keys=('task_id','nonce','revision','commit','path','source_sha256')
    if set(p)!=set(keys)|{'before','after'} or type(p['revision']) is not int or any(p[k]!=t[k] for k in keys): raise ValueError('identity')
    source=t['source']
    if hashlib.sha256(source.encode()).hexdigest()!=t['source_sha256']: raise ValueError('source hash')
    before='if(body.byteLength>remaining){remaining=0;'
    after='if(body.byteLength>remaining){remaining=0;stopped=true;'
    if source.count(before)!=1: raise ValueError('edit policy')
    expected=source.replace(before,after,1)
    old,new=p['before'],p['after']
    if not isinstance(old,str) or not isinstance(new,str) or not old or source.count(old)!=1 or source.replace(old,new,1)!=expected: raise ValueError('edit policy')
    return expected.encode()
def evaluate(t,raw,runner=run):
    candidate=validate(t,raw)
    baseline=runner({PATH:t['source'].encode()},CHECKS,3)
    if baseline['status']!='FAIL' or baseline['failed_assertions']!=['oversized response blocks subsequent empty response']: raise ValueError('baseline')
    result=runner({PATH:candidate},ADVERSARIAL,6)
    if result['status']!='PASS' or result['exit_code']!=0: raise ValueError('candidate rejected')
    return candidate,dict(baseline=baseline,candidate=result,sha256=hashlib.sha256(candidate).hexdigest())
