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
        result=evaluate(inv,record)
        tag='HW23_REVIEW:HW-TRIAL-022::AI-022-BUDGET'
        store.ensure_line('inbox',tag,tag+' '+json.dumps(result,sort_keys=True))
        store.ensure_line('log',tag,tag+' '+result['decision'])
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__': main()
