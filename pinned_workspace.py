import os,re,subprocess,tempfile
from pathlib import Path
from contextlib import contextmanager
from pinned_inventory import inventory

@contextmanager
def workspace(source,task,approval):
    pin=task['commit']
    if not re.fullmatch('[0-9a-f]{40}',pin): raise ValueError('pin')
    source=Path(source).resolve(strict=True)
    env={'PATH':'/usr/bin:/bin','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_REPLACE_OBJECTS':'1','GIT_TERMINAL_PROMPT':'0'}
    def git(*args):
        return subprocess.check_output(['/usr/bin/git','-c','core.hooksPath=/dev/null',*args],env=env,timeout=60,stderr=subprocess.PIPE)
    with tempfile.TemporaryDirectory(prefix='hw-pinned-') as d:
        target=Path(d)/'repo'
        git('clone','--no-local','--no-checkout','--',str(source),str(target))
        git('-C',str(target),'checkout','--detach',pin)
        inventory(target,pin,task['files'],approval['files'])
        yield target
