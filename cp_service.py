import json,hashlib,time
from pathlib import Path
from oauth_transport import private_read,private_write
from pinned_inventory import inventory
from cp_runner import check,evaluate
from generic_gemini import generate
from usage_meter import measure
from shared_budget import reserve, MAX_DAILY_CALLS
def rows(p,cfg):
    c=json.loads(private_read(p/'cp-config.json'))
    root=Path(cfg['cp_checkout']).resolve()
    from scheduled_batch import batch_rows
    batch=batch_rows(c,cfg)
    if {t['id'] for t in c['tasks'].values()} & {id for id,_ in batch}: raise ValueError('duplicate CP identity')
    for lane,t in c['tasks'].items():
        yield t['id'],{'lane':lane,'repository':cfg['cp_repository'],'files':[t['path']],'cp':t,'commit':c['commit'],'root':str(root)}
    yield from batch
def run(p,row):
    t=row['cp']; path=t['path']; test=t['test']
    inv=inventory(row['root'],row['commit'],[path,test],[path,test])
    source,tests=inv[path],inv[test]
    name,testname=Path(path).name,Path(test).name
    baseline=check(source,tests,name,testname)
    if baseline['status']!='FAIL' or baseline['executed']!=3: raise ValueError('baseline not demonstrated')
    digest=hashlib.sha256(source).hexdigest()
    payload=json.dumps({'objective':t['objective'],'files':[{'path':path,'before_sha256':digest,'source':source.decode()}],'acceptance_tests':tests.decode()})
    history=[]; seen=set()
    for attempt in range(1,3 if row['lane']=='free-api' else 2):
        if row['lane']=='free-api':
            feedback=history[-1] if history else None
            bound=2*(len(payload.encode())+len(json.dumps(feedback).encode()))+16384
            if not reserve(p/'ledger.db',t['id']+'::'+str(attempt),daily_limit=MAX_DAILY_CALLS,token_bound=bound): raise ValueError('budget')
            with measure(p/'ledger.db',t['id']+'::'+str(attempt),'gemini','gemini-3.1-flash-lite',t['id']):
                raw=generate(payload,private_read(p/'gemini.key').strip(),free_confirmed=True,feedback=feedback,control_db=p/'service-backlog.db')
        else:
            raw=private_read(p/(t['id']+'.proposal.json'))
        edits=json.loads(raw)
        if not isinstance(edits,list) or len(edits)!=1: raise ValueError('one edit')
        e=edits[0]
        if set(e)!={'path','before_sha256','replacement'} or e['path']!=path or e['before_sha256']!=digest: raise ValueError('scope')
        sha=hashlib.sha256(e['replacement'].encode()).hexdigest()
        if sha in seen: return dict(result,reason='repeated patch',attempts=attempt)
        seen.add(sha)
        private_write(p/(t['id']+'.attempt-'+str(attempt)+'.json'),json.dumps(e))
        diagnostics=[]
        result=evaluate(source,e['replacement'].encode(),tests,name,testname,diagnostics.append)
        private_write(p/(t['id']+'.attempt-'+str(attempt)+'.tap'),''.join(diagnostics))
        result['candidate_sha256']=sha
        result['attempts']=attempt
        if result['status']=='PASS':
            private_write(p/(t['id']+'.candidate.json'),json.dumps(e))
            return result
        history.append({'status':'FAIL','candidate':e['replacement'],'diagnostics':''.join(diagnostics)[:12000]})
    return result

def delivery_plan(p,row,result):
    if result['status']!='PASS': raise ValueError('QA failed')
    t=row['cp']; path=t['path']
    e=json.loads(private_read(p/(t['id']+'.candidate.json')))
    inv=inventory(row['root'],row['commit'],[path],[path])
    if e['path']!=path or e['before_sha256']!=hashlib.sha256(inv[path]).hexdigest(): raise ValueError('candidate scope')
    if hashlib.sha256(e['replacement'].encode()).hexdigest()!=result['candidate_sha256']: raise ValueError('candidate changed')
    identity=hashlib.sha256(json.dumps([row,e],sort_keys=True).encode()).hexdigest()
    branch=('implementation/'+t['id'].lower()+'-worker' if row.get('batch') else 'implementation/'+t['id'][:5].lower()+'-worker')
    return {'repository':row['repository'],'branch':branch,'parent':row['commit'],'files':{path:e['replacement']},'identity':identity,'message':'Hybrid Worker '+identity+' [skip ci]'}
