import json,hashlib,subprocess,tempfile,sys
from pathlib import Path
from quality_gate import evaluate
from dispatch_checkpoint import deliver
SOURCE='def shipping(cents):\n    return 0 if cents > 5000 else 499\n'
TASK={'task_id':'HW-SCHEDULED-001','nonce':'GEMINI-001','revision':1,'objective':'Fix shipping threshold: free shipping starts at exactly 5000 cents. Preserve behavior below and above threshold.','source':SOURCE,'source_sha256':hashlib.sha256(SOURCE.encode()).hexdigest()}
def check(staged,code):
    with tempfile.TemporaryDirectory() as d:
        Path(d,'subject.py').write_bytes(staged['subject.py'])
        r=subprocess.run(['bwrap','--unshare-all','--die-with-parent','--clearenv','--ro-bind','/usr','/usr','--ro-bind-try','/lib','/lib','--ro-bind-try','/lib64','/lib64','--ro-bind',d,'/work','--chdir','/work','/usr/bin/python3','-I','-c',"import sys; sys.path.insert(0,'/work'); from subject import shipping; "+code],capture_output=True,timeout=10)
        return {'status':'PASS' if r.returncode==0 else 'FAIL','exit_code':r.returncode}
def execute(proposal):
    if set(proposal)!={'task_id','nonce','revision','source_sha256','replacement'} or any(proposal[k]!=TASK[k] for k in ('task_id','nonce','revision','source_sha256')): raise ValueError('scope')
    candidate=proposal['replacement']
    if not isinstance(candidate,str) or len(candidate)>512: raise ValueError('size')
    import ast
    tree=ast.parse(candidate)
    allowed=(ast.Module,ast.FunctionDef,ast.arguments,ast.arg,ast.Return,ast.IfExp,ast.Compare,ast.Name,ast.Load,ast.Constant,ast.GtE,ast.Gt,ast.Lt,ast.LtE,ast.Eq)
    if any(type(n) not in allowed for n in ast.walk(tree)): raise ValueError('unsupported syntax')
    if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef) or tree.body[0].name!='shipping' or tree.body[0].decorator_list or len(tree.body[0].body)!=1 or not isinstance(tree.body[0].body[0],ast.Return): raise ValueError('function shape')
    a=lambda s:check(s,'assert shipping(5000)==0')
    b=lambda s:check(s,'assert shipping(4999)==499; assert shipping(5001)==0; assert shipping(0)==499')
    baseline=evaluate({'subject.py':SOURCE.encode()},a,b)
    if baseline['checks']['acceptance']['status']!='FAIL': raise ValueError('baseline')
    return dict(evaluate({'subject.py':candidate.encode()},a,b),baseline=baseline,proposal=proposal)
