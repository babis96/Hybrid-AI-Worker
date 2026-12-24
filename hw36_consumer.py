import json,time,fcntl,os,stat
from pathlib import Path
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from hw36_commit import commit_candidate,BASE
from hw36_adapter import task,validate
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json'))
        cfg=json.loads(private_read(p/'approval-local.json'))
        if cfg['repository']!='babis96/QA-Workstation-': raise ValueError('repository')
        root=cfg['checkout']
        t=task(root,BASE)
        drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=store.pending()
        if not raw or json.loads(raw)!=t: raise ValueError('pending mismatch')
        deadline=time.monotonic()+900
        folder=Path('/mnt/c/Users/Anastasis/Downloads')
        while time.monotonic()<deadline:
            for path in folder.glob('hw36-proposal*.txt'):
                with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
                    if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError('not regular')
                    proposal=f.read(4097).decode().strip()
                validate(t,proposal)
                result=commit_candidate(root,proposal)
                marker='HW36_RESULT:HW36-1::PRIVATE036'
                line=marker+' '+json.dumps(result,sort_keys=True)
                store.ensure_line('inbox',marker,line)
                store.ensure_line('log',marker,line)
                store.clear_if_equal(raw)
                print(json.dumps(result,sort_keys=True))
                return
            time.sleep(2)
        raise TimeoutError('no proposal')
if __name__=='__main__': main()
