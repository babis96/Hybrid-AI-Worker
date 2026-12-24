import os,re,subprocess,hashlib
from pathlib import Path
def inventory(root,commit,paths,allowed):
    root=Path(root).resolve()
    if not re.fullmatch(r'[0-9a-f]{40}',commit): raise ValueError('commit')
    if not isinstance(paths,list) or not 1<=len(paths)<=32 or len(set(paths))!=len(paths): raise ValueError('paths')
    def git(*args):
        return subprocess.check_output(['/usr/bin/git','-C',str(root),'-c','core.hooksPath=/dev/null',*args],env={'PATH':'/usr/bin:/bin','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_REPLACE_OBJECTS':'1','GIT_TERMINAL_PROMPT':'0'},timeout=15)
    if git('rev-parse','HEAD').decode().strip()!=commit: raise ValueError('stale checkout')
    out={}
    for p in paths:
        if p not in allowed or not re.fullmatch(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*',p) or any(x in ('.','..','.git') for x in p.split('/')): raise ValueError('path')
        entry=git('ls-tree',commit,'--',p).decode().strip()
        if not entry.startswith(('100644 blob ','100755 blob ')) or entry.split('\t',1)[-1]!=p: raise ValueError('not regular tracked file')
        obj=entry.split()[2]
        size=int(git('cat-file','-s',obj))
        if not 0<=size<=65536: raise ValueError('file size')
        data=git('cat-file','blob',obj)
        if len(data)!=size: raise ValueError('size mismatch')
        data.decode('utf-8')
        out[p]=data
    if sum(map(len,out.values()))>262144: raise ValueError('inventory size')
    return out
def digest(inv):
    return hashlib.sha256(b''.join(p.encode()+b'\0'+hashlib.sha256(inv[p]).digest() for p in sorted(inv))).hexdigest()
