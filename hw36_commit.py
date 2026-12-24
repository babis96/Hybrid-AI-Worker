import subprocess,tempfile,os
from pathlib import Path
from hw36_adapter import PATH,task,evaluate
BRANCH='implementation/hw036-scheduled-pilot'
BASE='a93e10f9fb6cc7de15c367dc1a19120f0a1d40fa'
def commit_candidate(root,raw):
    root=Path(root).resolve()
    env={'PATH':'/usr/bin:/bin','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_REPLACE_OBJECTS':'1','GIT_TERMINAL_PROMPT':'0','GIT_AUTHOR_NAME':'Hybrid Worker','GIT_AUTHOR_EMAIL':'worker@localhost','GIT_COMMITTER_NAME':'Hybrid Worker','GIT_COMMITTER_EMAIL':'worker@localhost'}
    def git(*args,cwd=root):
        return subprocess.check_output(['/usr/bin/git','-C',str(cwd),'-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false',*args],env=env,timeout=30).decode().strip()
    t=task(root,BASE)
    candidate,evidence=evaluate(t,raw)
    ref='refs/heads/'+BRANCH
    existing=git('rev-parse',ref)
    if existing!=BASE:
        if git('rev-parse',existing+'^')!=BASE or git('diff','--name-only',BASE,existing)!=PATH: raise ValueError('existing commit mismatch')
        if subprocess.check_output(['/usr/bin/git','-C',str(root),'show',existing+':'+PATH],env=env,timeout=30)!=candidate: raise ValueError('existing bytes mismatch')
        return dict(evidence,commit=existing,parent=BASE,branch=BRANCH,pushed=False)
    with tempfile.TemporaryDirectory() as d:
        w=Path(d)/'work'
        git('worktree','add','--detach',str(w),BASE)
        try:
            p=w/PATH
            if p.is_symlink() or p.read_bytes()!=t['source'].encode(): raise ValueError('worktree mismatch')
            p.write_bytes(candidate)
            git('add','--',PATH,cwd=w)
            if git('diff','--cached','--name-only',cwd=w)!=PATH: raise ValueError('changed paths')
            git('commit','-m','HW036: stop execution after byte budget exceedance',cwd=w)
            sha=git('rev-parse','HEAD',cwd=w)
            if git('rev-parse','HEAD^',cwd=w)!=BASE or git('diff','--name-only',BASE,sha,cwd=w)!=PATH: raise ValueError('commit gate')
            if subprocess.check_output(['/usr/bin/git','-C',str(w),'show',sha+':'+PATH],env=env,timeout=30)!=candidate: raise ValueError('content mismatch')
            git('update-ref','refs/heads/'+BRANCH,sha,BASE)
            return dict(evidence,commit=sha,parent=BASE,branch=BRANCH,pushed=False)
        finally:
            git('worktree','remove','--force',str(w))
