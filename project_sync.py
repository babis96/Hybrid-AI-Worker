import re,subprocess,tempfile,os
from pathlib import Path

ALLOWED={'babis96/QA-Workstation-'}
def read_pinned(repository,commit,path,credential=None):
    if repository not in ALLOWED or not re.fullmatch(r'[0-9a-f]{40}',commit): raise ValueError('scope')
    if path not in ('PRODUCT_MASTER_BACKLOG.md','WORKER_TASKS.json'): raise ValueError('path')
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0',GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull)
    with tempfile.TemporaryDirectory() as d:
        if credential is not None:
            from oauth_transport import private_read
            token=private_read(Path(credential)).strip()
            if not re.fullmatch(r'[A-Za-z0-9_]{20,255}',token): raise ValueError('credential format')
            import base64
            env.update(GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='http.https://github.com/.extraHeader',GIT_CONFIG_VALUE_0='Authorization: Basic '+base64.b64encode(('x-access-token:'+token).encode()).decode())
        def git(*args):
            return subprocess.check_output(['git','-C',d,'-c','protocol.file.allow=never','-c','http.followRedirects=false',*args],env=env,timeout=30,stderr=subprocess.DEVNULL)
        git('init','--bare')
        git('fetch','--no-tags','--depth=1','https://github.com/'+repository+'.git',commit)
        if git('rev-parse','FETCH_HEAD').decode().strip()!=commit: raise ValueError('pin mismatch')
        size=int(git('cat-file','-s',commit+':'+path))
        if size>262144: raise ValueError('size')
        return git('show',commit+':'+path).decode('utf-8')
