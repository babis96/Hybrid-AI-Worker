import os,json,hashlib,stat,fcntl,tempfile
from contextlib import contextmanager,closing
from pathlib import Path
from local_reuse_lane import authorize_local,execute_local
from certified_reuse import backend
from safe_reuse import private_json
from permission_reuse import BLOBS
from qa_eligibility import digest

@contextmanager
def locked(root,id,row):
    import re
    if not re.fullmatch('[A-Za-z0-9_-]{1,80}',id): raise ValueError('id')
    d=Path(root)/'reuse-approvals'/id
    for p in (Path(root),d.parent,d):
        s=p.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700: raise ValueError('private directory')
    fd=os.open(d/'transaction.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'r+') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o600 or s.st_nlink!=1: raise ValueError('private lock')
        fcntl.flock(f,fcntl.LOCK_EX)
        authorize_local(root,id,row)
        yield d

def atomic(path,obj):
    fd,name=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(obj,f,sort_keys=True); f.flush(); os.fsync(f.fileno())
        os.link(name,path)
        d=os.open(path.parent,os.O_DIRECTORY)
        try: os.fsync(d)
        finally: os.close(d)
    finally: os.unlink(name)

def verify(d,row,token):
    envelope=private_json(d/'transaction.json')
    if envelope.get('token')!=token or envelope.get('row_digest')!=digest(row): raise ValueError('transaction identity')
    fd=os.open(d/'candidate.mjs',os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o600 or s.st_size>262144: raise ValueError('candidate file')
        raw=f.read()
    if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=BLOBS['candidate']: raise ValueError('candidate drift')
    expected={'status':'PASS','scope':'local-staging-only','evidence_sha256':row['evidence_sha256'],'delivery':False,'gemini_calls':0}
    if envelope.get('result')!=expected or private_json(d/'receipt.json')!=expected: raise ValueError('receipt drift')
    return expected

def recover(root,id,row,token):
    with locked(root,id,row) as d:
        return verify(d,row,token)

def execute(root,id,row,queue):
    with locked(root,id,row) as d:
        with closing(queue.connect()) as c:
            claim=c.execute("SELECT token,payload FROM backlog WHERE id=? AND state='RUNNING'",(id,)).fetchone()
        if not claim or json.loads(claim[1])!=row: raise ValueError('reservation missing')
        token=claim[0]
        if (d/'transaction.json').exists(): return verify(d,row,token)
        result=execute_local(root,id,row,backend(root))
        authorize_local(root,id,row)
        atomic(d/'transaction.json',{'token':token,'row_digest':digest(row),'result':result})
        return verify(d,row,token)

def revoke(root,id,row):
    with locked(root,id,row) as d:
        atomic(d/'revoked',{'revoked':True})
