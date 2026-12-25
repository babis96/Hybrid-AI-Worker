"""Host-side black-box permission regression. Unsupported scopes fail closed."""
import json,tempfile,hashlib
from pathlib import Path
from dispatcher import dispatch
from live_attempt_gate import digest
from certified_node_runner import run

PATH='lib/onboarding/permission-guard.mjs'
CHECKS=('valid','invalid_expiry','missing_expiry','expired','foreign_origin','write_denied')

def regression(task,approval,inv,edits):
    report={'status':'FAIL','candidate_sha256':digest(edits),'checks':{}}
    if task['suite']!='node-permission' or set(inv)!={PATH}: return report
    def inspect(staged):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'candidate.mjs').write_bytes(staged[PATH])
            base={'status':'ACTIVE','allowedOrigins':['https://example.test'],'expiresAt':'2099-01-01T00:00:00Z'}
            action={'url':'https://example.test/ok','method':'GET'}
            cases=[(base,action,True),(dict(base,expiresAt='bad'),action,False),({k:v for k,v in base.items() if k!='expiresAt'},action,False),(dict(base,expiresAt='2000-01-01T00:00:00Z'),action,False),(base,dict(action,url='https://foreign.test/'),False),(base,dict(action,method='POST'),False)]
            for name,(permission,act,expected) in zip(CHECKS,cases):
                script="import {evaluateAction} from './candidate.mjs'; const r=await evaluateAction("+json.dumps(permission)+","+json.dumps(act)+",{nowMs:1700000000000}); console.log(JSON.stringify(r.allowed));"
                try:
                    proc=run(root,['--input-type=module','-e',script])
                    actual=json.loads(proc.stdout)
                    ok=proc.returncode==0 and type(actual) is bool and actual is expected
                except (ValueError,OSError,TypeError): ok=False
                report['checks'][name]={'status':'PASS' if ok else 'FAIL','exit_code':0 if ok else 1,'executed':True}
        return {'status':'PASS' if all(c['status']=='PASS' for c in report['checks'].values()) else 'FAIL'}
    envelope={k:task[k] for k in ('task_id','nonce','revision','suite')}
    envelope['edits']=edits
    result=dispatch(envelope,inv,{task['suite']:set(approval['files'])},{task['suite']:inspect})
    report['status']=result['status']
    return report
