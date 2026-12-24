import os,stat,hashlib,json,sys
from pathlib import Path
from approved_inbox import receive
from synthetic_registry import registry,execute
from oauth_transport import private_dir,private_write
def read(path):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError('regular file required')
        raw=f.read(4097)
    if len(raw)>4096: raise ValueError('size')
    prefix=b'HW33_PROPOSAL:'
    if not raw.startswith(prefix): raise ValueError('prefix')
    return raw[len(prefix):].decode('utf-8').strip()
def main():
    if len(sys.argv)!=2: raise SystemExit('explicit proposal path required')
    import fcntl
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        raw=read(sys.argv[1])
        result=receive(raw,registry(),p/'hw33-receipts.db',execute)
        digest=hashlib.sha256(raw.encode()).hexdigest()
        private_write(p/('hw33-archive-'+digest+'.json'),json.dumps({'proposal':json.loads(raw),'result':result},sort_keys=True))
        print(json.dumps(result,sort_keys=True))
        if result['status']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
