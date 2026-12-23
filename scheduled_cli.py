import json,fcntl
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from scheduled_trial import TASK,execute
from proposal_import import parse
from dispatch_checkpoint import deliver
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        s=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=s.pending()
        if not raw: print('IDLE'); return
        if json.loads(raw)!=TASK: raise ValueError('task mismatch')
        marker='HW31_PROPOSAL:HW-SCHEDULED-001 '
        lines=[l for l in s.read('inbox')[0].splitlines() if l.startswith(marker)]
        if not lines: print('WAITING FOR GEMINI'); return
        if len(lines)!=1 or len(lines[0])>4096: raise ValueError('proposal conflict')
        proposal=parse(lines[0])
        result=deliver(s,p/'scheduled31.db',proposal,execute)
        s.clear_if_equal(raw)
        print(json.dumps(result,sort_keys=True))
        if result['status']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
