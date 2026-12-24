import os,stat,sys,json
from proposal_import import parse,PREFIX
def read_proposal(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError('regular file required')
        raw=f.read(4097)
    if len(raw)>4096: raise ValueError('size')
    return parse(raw.decode('utf-8').rstrip('\r\n'))
def main():
    import fcntl
    from oauth_transport import private_dir,private_read,service
    from google_docs_adapter import DocsStore
    from scheduled_trial import TASK,execute
    from dispatch_checkpoint import deliver
    from googleapiclient.discovery import build
    if len(sys.argv)!=2: raise SystemExit('explicit proposal path required')
    proposal=read_proposal(sys.argv[1])
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        s=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=s.pending()
        if not raw or json.loads(raw)!=TASK: raise ValueError('pending mismatch')
        marker=PREFIX.rstrip()
        s.ensure_line('inbox',marker,PREFIX+json.dumps(proposal,sort_keys=True))
        result=deliver(s,p/'scheduled31.db',proposal,execute)
        s.clear_if_equal(raw)
        print(json.dumps(result,sort_keys=True))
        if result['status']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
