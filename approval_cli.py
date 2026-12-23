"""One-shot private approval delivery using locally provisioned trusted checkout."""
import json,fcntl
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from approval_delivery import deliver
from approved_worktree import apply
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json'))
        config=json.loads(private_read(p/'approval-local.json'))
        drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        result=deliver(store,p/'ledger.db',lambda e:apply(config['checkout'],e['approval'],dependencies=config['dependencies']),{(config['repository'],config['branch'])})
        print(json.dumps(result,sort_keys=True) if result else 'IDLE')
if __name__=='__main__': main()
