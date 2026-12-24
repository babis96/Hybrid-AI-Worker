import json,hashlib,fcntl
from dispatcher import dispatch
from dispatch_runners import run
from dispatch_checkpoint import deliver
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
def fixture(suite):
    if suite=='python':
        p='value.py'; inv={p:b'x=1\n','test_value.py':b'import unittest\nfrom value import x\nclass T(unittest.TestCase):\n def test_value(self): self.assertEqual(x,2)\n'}
    elif suite=='node':
        p='value.cjs'; inv={p:b'module.exports=1;','value.test.cjs':b"const test=require('node:test');const assert=require('node:assert/strict');test('value',()=>assert.equal(require('./value.cjs'),2));"}
    elif suite=='playwright':
        p='value.cjs'; inv={p:b'module.exports=1;','value.spec.cjs':b"const {test}=require('@playwright/test');if(require('./value.cjs')===2)test('synthetic',async()=>{});"}
    else: raise ValueError('suite')
    t={'task_id':'HW-TRIAL-021','nonce':'SYNTHETIC-'+suite,'revision':1,'suite':suite,'edits':[{'path':p,'before_sha256':hashlib.sha256(inv[p]).hexdigest(),'old':'1','new':'2'}]}
    return t,inv,{suite:{p}}
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=store.pending()
        if not raw: print('IDLE'); return
        expected={'scope':'synthetic-dispatch','tasks':[fixture(s)[0] for s in ('python','node','playwright')]}
        if json.loads(raw)!=expected: raise ValueError('unapproved batch')
        deps=json.loads(private_read(p/'approval-local.json'))['dependencies']
        results=[]
        for t in expected['tasks']:
            s=t['suite']; _,inv,policy=fixture(s)
            results.append(deliver(store,p/'ledger.db',t,lambda task:dispatch(task,inv,policy,{s:lambda staged:run(s,staged,deps)})))
        store.clear_if_equal(raw)
        print(json.dumps(results,sort_keys=True))
        if any(r['status']!='PASS' for r in results): raise SystemExit(1)
if __name__=='__main__': main()
