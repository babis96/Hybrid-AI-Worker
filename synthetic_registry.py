import ast,hashlib
from scheduled_trial import check
from quality_gate import evaluate
def registry():
    out={}
    for i,threshold in enumerate((100,500,5000),1):
        source=f'def shipping(cents):\n    return 0 if cents > {threshold} else 499\n'
        a=dict(task_id=f'HW33-{i}',nonce='SYNTHETIC',revision=1,source=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),threshold=threshold)
        out[a['task_id']+'::'+a['nonce']]=a
    return out
def execute(a,p):
    n=a['threshold']
    expected=f'def shipping(cents):\n    return 0 if cents >= {n} else 499\n'
    if ast.dump(ast.parse(p['replacement']))!=ast.dump(ast.parse(expected)): raise ValueError('unsupported synthetic candidate')
    acceptance=lambda s:check(s,f'assert shipping({n})==0')
    adversarial=lambda s:check(s,f'assert shipping({n-1})==499; assert shipping({n+1})==0; assert shipping(0)==499')
    baseline=evaluate({'subject.py':a['source'].encode()},acceptance,adversarial)
    if baseline['checks']['acceptance']['status']!='FAIL' or baseline['checks']['adversarial']['status']!='PASS': raise ValueError('baseline')
    return dict(evaluate({'subject.py':p['replacement'].encode()},acceptance,adversarial),baseline=baseline,task_id=a['task_id'])
