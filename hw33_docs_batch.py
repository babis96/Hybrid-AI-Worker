import json,re,time,fcntl
from pathlib import Path
from approved_inbox import receive
from synthetic_registry import registry,execute
from hw33_receive import read
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore

def deliver(store,folder,db,seconds=360):
    reg=registry()
    raw=store.pending()
    if not raw:
        for identity in reg:
            marker='HW33_RESULT:'+identity+' '
            lines=[]
            for channel in ('inbox','log'):
                content,_=store.read(channel)
                matches=[x for x in content.splitlines() if x.startswith(marker)]
                if len(matches)!=1: raise ValueError('no approved pending batch')
                lines.append(matches[0])
            result=json.loads(lines[0][len(marker):])
            if lines[0]!=lines[1] or result.get('status')!='PASS' or result.get('task_id')!=reg[identity]['task_id']: raise ValueError('receipt mismatch')
        return {'status':'PASS','completed':3,'already_delivered':True}
    pending=json.loads(raw)
    expected=[{k:v for k,v in a.items() if k!='threshold'} | {'objective':f"Free shipping starts at exactly {a['threshold']} cents; preserve other behavior."} for a in reg.values()]
    if pending!={'scope':'synthetic-hw33','tasks':expected}: raise ValueError('pending mismatch')
    deadline=time.monotonic()+seconds
    done=set()
    visited=set()
    while time.monotonic()<deadline:
        for i,path in enumerate(Path(folder).iterdir()):
            if i>=10000: raise ValueError('directory limit')
            if not re.fullmatch(r'hw33-proposal(?: \([0-9]{1,6}\))?\.txt',path.name) or path in visited: continue
            proposal=read(path)
            result=receive(proposal,reg,db,execute)
            p=json.loads(proposal)
            identity=p['task_id']+'::'+p['nonce']
            marker='HW33_RESULT:'+identity
            line=marker+' '+json.dumps(result,sort_keys=True,separators=(',',':'))
            store.ensure_line('inbox',marker,line)
            store.ensure_line('log',marker,line)
            if result['status']!='PASS': raise ValueError('quality gate failed')
            done.add(identity)
            visited.add(path)
            if done==set(reg):
                store.clear_if_equal(raw)
                return {'status':'PASS','completed':len(done)}
        time.sleep(1)
    raise TimeoutError('batch incomplete')

def main():
    import sys
    from googleapiclient.discovery import build
    if len(sys.argv)!=2: raise SystemExit('explicit downloads folder required')
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json'))
        drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
        docs=build('docs','v1',credentials=drive._http.credentials,cache_discovery=False)
        print(json.dumps(deliver(DocsStore(docs,ids),sys.argv[1],p/'hw33-receipts.db')))
if __name__=='__main__': main()
