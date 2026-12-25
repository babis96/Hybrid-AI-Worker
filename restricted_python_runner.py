import ast,json,tempfile
from pathlib import Path
from certified_node_runner import run_python
PATH='real_dispatch.py'
SUITE='python-failure-class'
def cases():
    tree=ast.parse(Path(__file__).with_name('test_live001_acceptance.py').read_text())
    return [case for name in ('CASES','CANDIDATE_CASES') for case in next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in n.targets))]
def extract(raw):
    tree=ast.parse(raw)
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='failure_class']
    if len(nodes)!=1: raise ValueError('function scope')
    node=nodes[0]
    tree.body.remove(node)
    allowed='FunctionDef arguments arg Return If For Assign Name Load Store Constant Call Attribute Compare Eq NotEq Is IsNot In NotIn BoolOp And Or UnaryOp Not Tuple List Dict Pass Break Continue Subscript'.split()
    if len(list(ast.walk(node)))>500 or node.decorator_list or node.returns or ast.dump(node.args)!=ast.dump(ast.parse('def f(result): pass').body[0].args): raise ValueError('signature')
    for n in ast.walk(node):
        if type(n).__name__ not in allowed: raise ValueError('AST scope')
        if isinstance(n,ast.Name) and (n.id.startswith('_') or isinstance(n.ctx,ast.Store) and n.id in ('type','isinstance','int','dict','bool','str','list','tuple','result')): raise ValueError('name')
        if isinstance(n,ast.Attribute) and n.attr not in ('get','values'): raise ValueError('attribute')
        if isinstance(n,ast.Call) and not (isinstance(n.func,ast.Name) and n.func.id in ('type','isinstance') or isinstance(n.func,ast.Attribute) and n.func.attr in ('get','values')): raise ValueError('call')
        if isinstance(n,ast.Assign) and any(not isinstance(t,ast.Name) for t in n.targets): raise ValueError('assignment')
        if isinstance(n,ast.For) and not (isinstance(n.target,ast.Name) and isinstance(n.iter,ast.Call) and isinstance(n.iter.func,ast.Attribute) and n.iter.func.attr=='values'): raise ValueError('loop')
    return ast.dump(tree),ast.unparse(node)
def evaluate(staged,baseline):
    if set(staged)!={PATH} or set(baseline)!={PATH}: raise ValueError('path')
    old,_=extract(baseline[PATH]); new,source=extract(staged[PATH])
    if old!=new: raise ValueError('unrelated code changed')
    checks={}
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        (root/'candidate.py').write_text(source)
        for i,(value,expected) in enumerate(cases(),1):
            script=source+'\nprint(failure_class('+repr(value)+'))'
            proc=run_python(root,['-c',script])
            ok=proc.returncode==0 and proc.stdout==expected+'\n'
            checks[str(i)]={'status':'PASS' if ok else 'FAIL','exit_code':0 if ok else 1,'executed':True}
    return {'status':'PASS' if all(c['status']=='PASS' for c in checks.values()) else 'FAIL','checks':checks}
