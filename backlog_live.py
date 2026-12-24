import json,fcntl,sys,subprocess
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from backlog import Backlog
from backlog_bridge import ingest,deliver_completed
from bounded_loop import run
def routes():
    def prepare(x):
        if type(x) is not int or x!=2: raise ValueError('fixture only')
        return {'x':x}
    def check(s,negative=False):
        code='assert -int(__import__("sys").argv[1]) == -2' if negative else 'assert int(__import__("sys").argv[1]) == 2'
        r=subprocess.run([sys.executable,'-I','-c',code,str(s['x'])],capture_output=True,timeout=5)
        return {'status':'PASS' if r.returncode==0 else 'FAIL','exit_code':r.returncode}
    return {'python':(prepare,check,lambda s:check(s,True))}
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json'))
        drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        b=Backlog(p/'backlog28.db')
        registry=routes()
        ingest(b,store,registry)
        result=run(b,registry,max_tasks=3,max_seconds=30)
        delivered=deliver_completed(b,store)
        print(json.dumps({'run':result,'delivered':delivered},sort_keys=True))
        if result['reason'] not in ('IDLE','BOUND') or any(r['status']!='PASS' for _,r in result['results']): raise SystemExit(1)
if __name__=='__main__': main()
