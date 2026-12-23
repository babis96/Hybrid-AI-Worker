import json,fcntl,hashlib,sys
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from generic_delivery import deliver
from generic_executor import execute
from task_policy import plan
def fixture():
    inventory={'a.py':b'x=1','b.py':b'y=1','test_ab.py':b'import unittest\nfrom a import x\nfrom b import y\nclass T(unittest.TestCase):\n def test_sum(self): self.assertEqual(x+y,4)\n def test_isolation(self):\n  import os,socket\n  self.assertFalse(os.path.exists("/home"))\n  with self.assertRaises(OSError): socket.create_connection(("192.0.2.1",80),timeout=1)\n'}
    policy={'files':{'a.py','b.py'},'suites':{'unit':{'modules':['test_ab'],'expected':2}}}
    task={'task_id':'HW-TRIAL-018','nonce':'GENERIC-018-PILOT','revision':1,'objective':'increase both values','files':['a.py','b.py'],'suite':'unit'}
    patch=[{'path':k,'before_sha256':v,'replacement':inventory[k].decode().replace('1','2')} for k,v in plan(task,inventory,policy)['sources'].items()]
    return inventory,policy,{'scope':'synthetic-generic','task':task,'patch':patch}
def main():
    inventory,policy,e=fixture()
    if sys.argv[1:]==['--probe']:
        result=execute(e['task'],inventory,policy,e['patch'],approved=True)
        print(json.dumps(result,sort_keys=True))
        if result['status']!='PASS': raise SystemExit(1)
        return
    if sys.argv[1:]: raise ValueError('arguments')
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=store.pending()
        if raw is None: print('IDLE'); return
        if json.loads(raw)!=e: raise ValueError('only approved synthetic fixture')
        print(json.dumps(deliver(store,p/'ledger.db',inventory,policy,approved_digest=hashlib.sha256(raw.encode()).hexdigest()),sort_keys=True))
if __name__=='__main__': main()
