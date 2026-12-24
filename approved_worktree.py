"""Narrow approved patch execution. Trusted local Git repository only."""
import hashlib,json,os,subprocess,tempfile
from pathlib import Path
PATCH=[{'op':'add','path':'/scripts/test:list','value':'playwright test --list'}]
def git(repo,*args):
    env={'PATH':os.defpath,'HOME':str(repo),'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0'}
    return subprocess.check_output(['git','-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false','-C',str(repo),*args],env=env,stderr=subprocess.STDOUT,timeout=30)
def apply(repo,approval,*,dependencies=None):
    repo=Path(repo).resolve()
    if set(approval)!={'branch','commit','blob_sha','patch','approved'} or approval['approved'] is not True or approval['patch']!=PATCH: raise ValueError('approval policy')
    branch=approval['branch']
    if not isinstance(branch,str) or branch.lower() in ('main','master') or branch.startswith('-'): raise ValueError('branch policy')
    import re
    if not all(isinstance(approval[k],str) and re.fullmatch('[0-9a-f]{40}',approval[k]) for k in ('commit','blob_sha')): raise ValueError('sha policy')
    commit=git(repo,'rev-parse','--verify','refs/heads/'+branch).decode().strip()
    if commit!=approval['commit']: raise ValueError('stale commit')
    raw=git(repo,'show',commit+':package.json')
    if len(raw)>100000 or hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=approval['blob_sha']: raise ValueError('stale blob')
    with tempfile.TemporaryDirectory() as d:
        work=Path(d)/'work'
        git(repo,'worktree','add','--detach',str(work),commit)
        try:
            p=work/'package.json'
            if p.is_symlink() or p.read_bytes()!=raw: raise ValueError('unsafe source')
            original=json.loads(raw)
            if original['scripts'].get('test')!='playwright test' or 'test:list' in original['scripts']: raise ValueError('source policy')
            updated=json.loads(raw); updated['scripts']['test:list']='playwright test --list'
            p.write_text(json.dumps(updated,indent=2)+'\n')
            checked=json.loads(p.read_text())
            if checked['scripts'].pop('test:list')!='playwright test --list' or checked!=original: raise ValueError('validation')
            if git(work,'diff','--name-only').decode().splitlines()!=['package.json']: raise ValueError('unexpected changes')
            listing={}
            if dependencies is not None:
                from playwright_guard import list_tests
                listing=list_tests(work,dependencies)
            return {**listing,'status':'VALIDATED','structural_validation':True,'project_tests_executed':False,'patch':PATCH,'commit':commit}
        finally:
            git(repo,'worktree','remove','--force',str(work))
