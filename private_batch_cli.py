import json,fcntl
from pathlib import Path
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from backlog import Backlog
from backlog_bridge import deliver_completed
from private_backlog import registry,ingest_batch
from private_discovery import route
from private_regression import route as regression_route
from bounded_loop import run
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cfg=json.loads(private_read(p/'approval-local.json'))
        a=json.loads(private_read(p/'batch29-approval.json'))
        if any(a[k]!=cfg[k] for k in ('repository','branch')): raise ValueError('scope')
        root=Path(cfg['checkout']).resolve()
        routes=registry(root,a['node'])
        routes['private-discovery']=route(root,cfg['dependencies'],a['discovery'])
        routes['private-regression']=regression_route(root,a['regression'])
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        b=Backlog(p/'backlog29.db')
        ingest_batch(b,store,a['batch'])
        result=run(b,routes,max_tasks=3,max_seconds=300)
        delivered=deliver_completed(b,store)
        print(json.dumps({'run':result,'delivered':delivered},sort_keys=True))
        if {i for i,r in b.completed() if r['status']=='PASS'}!={t['id'] for t in a['batch']['tasks']}: raise SystemExit(1)
if __name__=='__main__': main()
