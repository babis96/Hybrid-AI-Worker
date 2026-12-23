import subprocess,re,json,sys
from pathlib import Path
def classify(paths,read):
    out=[]
    for p in paths:
        if not p.startswith('tests/') or not p.endswith(('.js','.mjs','.cjs','.ts','.tsx')): continue
        s=read(p)
        out.append({'path':p,'node_test':bool(re.search(r"""['"](?:node:)?test['"]""",s)),'playwright':bool(re.search(r"""['"]@playwright/test['"]""",s)),'default_discovery':bool(re.search(r'\.(?:spec|test)\.(?:[cm]?[jt]sx?)$',p))})
    return out
def audit(root):
    root=Path(root).resolve()
    def git(*args):
        return subprocess.check_output(['git','-C',str(root),*args],timeout=20)
    head=git('rev-parse','HEAD').decode().strip()
    paths=git('ls-tree','-r','--name-only','-z',head).decode().split('\0')
    rows=classify(paths,lambda p:git('show',head+':'+p).decode('utf-8'))
    return {'commit':head,'files':rows,'suspected_conflicts':[r['path'] for r in rows if r['node_test'] and r['default_discovery']]}
if __name__=='__main__': print(json.dumps(audit(sys.argv[1]),ensure_ascii=True,indent=2))
