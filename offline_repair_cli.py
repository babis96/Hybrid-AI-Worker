import json,hashlib,fcntl
from oauth_transport import private_dir,private_read,service
from pinned_inventory import inventory
from dispatcher import dispatch
from node_acceptance import run
from adversarial_budget import ADVERSARIAL
from acceptance_budget import CHECKS
def evaluate(inv,record,runner=run):
    baseline=runner(inv,CHECKS,3)
    if baseline['status']!='FAIL' or baseline['failed_assertions']!=['oversized response blocks subsequent empty response']: raise ValueError('baseline assertion mismatch')
    env={k:record[k] for k in ('task_id','nonce','revision','suite')}; env['edits']=record['edits']
    candidate=dispatch(env,inv,{env['suite']:set(inv)},{env['suite']:lambda staged:runner(staged,ADVERSARIAL,6)})
    return {'baseline':baseline,'candidate':candidate,'decision':'ACCEPT' if candidate['status']=='PASS' else 'REJECT'}
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        docs=build('docs','v1',credentials=drive._http.credentials,cache_discovery=False)
        from google_docs_adapter import DocsStore
        store=DocsStore(docs,ids)
        doc=docs.documents().get(documentId=ids['inbox']).execute()
        lines=''.join(e.get('textRun',{}).get('content','') for x in doc['body']['content'] for e in x.get('paragraph',{}).get('elements',[])).splitlines()
        marker='HW21_RESULT:HW-TRIAL-022::AI-022-BUDGET '
        hits=[x[len(marker):] for x in lines if x.startswith(marker)]
        if len(hits)!=1: raise ValueError('record')
        record=json.loads(hits[0]); cfg=json.loads(private_read(p/'approval-local.json')); a=json.loads(private_read(p/'real-approval.json'))
        if a['suite']!='node-budget' or a['repository']!=cfg['repository'] or a['branch']!=cfg['branch']: raise ValueError('approval')
        inv=inventory(cfg['checkout'],a['commit'],a['files'],a['files'])
        from real_dispatch import execute,SAFE_CASES
        import tempfile
        from pathlib import Path
        task={k:record[k] for k in ('task_id','nonce','revision','suite')}
        task.update({k:a[k] for k in ('repository','branch','commit','files')})
        task['nonce']='OFFLINE-024-REPLAY'
        task['objective']='Offline replay of rejected candidate and boundary-preserving repair'
        a=dict(a,task_sha256=hashlib.sha256(json.dumps(task,sort_keys=True,separators=(',',':')).encode()).hexdigest(),disclosure=True)
        def provider(payload,history):
            edits=record['edits']
            if not history: return json.dumps(edits)
            if len(history)!=1 or history[0]['status']!='FAIL' or set(history[0]['failed_cases'])!=set(SAFE_CASES[3:5]): raise ValueError('unexpected feedback')
            e=dict(edits[0]); old=e['new']; e['new']=old.replace('remaining <= 0 || ','')
            if e['new']==old: raise ValueError('unexpected candidate')
            return json.dumps([e])
        with tempfile.TemporaryDirectory() as d:
            result=execute(task,a,Path(cfg['checkout']),Path(d)/'offline.db',provider,None,True)
        if result['status']!='PASS' or [x['status'] for x in result['attempts']]!=['FAIL','PASS']: raise ValueError('repair not certified')
        result['decision']='ACCEPT'; result['provider']='offline replay'
        tag='HW24_REVIEW:HW-TRIAL-022::OFFLINE-024-REPLAY'
        store.ensure_line('inbox',tag,tag+' '+json.dumps(result,sort_keys=True))
        store.ensure_line('log',tag,tag+' '+result['decision'])
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__': main()
