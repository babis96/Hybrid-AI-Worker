"""One-shot private proposal delivery. No write access to GitHub."""
import json,fcntl,getpass
from oauth_transport import private_dir,private_read,private_write,service
from google_docs_adapter import DocsStore
from github_read import fetch
from proposal_delivery import deliver
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json'))
        allowed={tuple(x) for x in json.loads(private_read(p/'github-allow.json'))}
        drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
        docs=build('docs','v1',credentials=drive._http.credentials,cache_discovery=False)
        def read(repo,branch,path):
            token=getpass.getpass('Read-only GitHub token (hidden): ')
            if not token: raise ValueError('missing token')
            return fetch(repo,branch,path,token)
        result=deliver(DocsStore(docs,ids),p/'ledger.db',read,allowed)
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__': main()
