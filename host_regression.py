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
    if task['suite']!='node-permission': return other_regression(task,approval,inv,edits)
    if set(inv)!={PATH}: return report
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

OTHER_CHECKS={
 'node-budget':('oversize','within','exhaustion','zero','after_exhaustion','oversize_single'),
 'node-privacy':('clean','secret','token','missing_slug','foreign_slug','authorization'),
 'node-pricing':('negative_subtotal','discount_over','discount_negative','boundary','fraction','negative_shipping','negative_threshold','zero')
}
def expected_checks(suite):
    return CHECKS if suite=='node-permission' else OTHER_CHECKS.get(suite,())

def other_regression(task,approval,inv,edits):
    suite=task['suite']
    report={'status':'FAIL','candidate_sha256':digest(edits),'checks':{}}
    if suite not in OTHER_CHECKS or len(inv)!=1: return report
    path=next(iter(inv))
    if not path.endswith('.mjs'): return report
    if suite=='node-privacy' and path!='dashboard/privacy-guard.mjs': return report
    if suite=='node-pricing' and path!='lib/onboarding/pricing-rules.mjs': return report
    if suite=='node-budget':
        from acceptance_budget import CHECKS as source
        prefix=source[source.index('async function simulate'):source.index("test('")].replace('subject.mjs','candidate.mjs')
        prefix="import {installFixtureBrowserGuard} from './candidate.mjs';\n"+prefix
        cases=[('await simulate('+json.dumps(sizes)+','+str(limit)+')',expected) for sizes,limit,expected in [([6,0],5,['blocked','blocked']),([2,2],5,['allowed','allowed']),([5,0],5,['allowed','allowed']),([0],0,['allowed']),([5,1,0],5,['allowed','blocked','blocked']),([6],5,['blocked'])]]
    elif suite=='node-privacy':
        prefix="import {inspectExportPrivacy} from './candidate.mjs';"
        cases=[]
        for txt,slug,expected_slug,field,value in [('hello world','a','a','safe',True),('secret=supersecret123','a','a','findings','SECRET_LEAK'),('token=abcd1234efgh','a','a','findings','SECRET_LEAK'),('ok','','a','findings','CROSS_CLIENT_SLUG'),('clean','a','b','findings','CROSS_CLIENT_SLUG'),('Authorization: Basic dXNlcjpwYXNz','a','a','findings','SECRET_LEAK')]:
            expr='inspectExportPrivacy('+json.dumps(dict(text=txt,slug=slug,expectedSlug=expected_slug))+').'+field
            cases.append((expr if field=='safe' else expr+'.includes('+json.dumps(value)+')',True))
    else:
        prefix="import {computeCheckoutTotal,generateShippingBoundaryCases} from './candidate.mjs'; const throws=x=>{try{computeCheckoutTotal(x);return false}catch{return true}};"
        cases=[('throws('+json.dumps(x)+')',True) for x in [{'subtotalCents':-100},{'subtotalCents':1000,'discountPercent':120},{'subtotalCents':1000,'discountPercent':-5}]]
        cases.append(('generateShippingBoundaryCases({freeShippingThresholdCents:5000,shippingCents:400}).map(x=>x.expectedShippingCents)',[400,0,0]))
        cases.extend(('throws('+json.dumps(x)+')',True) for x in [{'subtotalCents':100.5},{'subtotalCents':1000,'shippingCents':-1},{'subtotalCents':1000,'freeShippingThresholdCents':-1}])
        cases.append(('computeCheckoutTotal({subtotalCents:0,discountPercent:0}).totalCents',400))
    def inspect(staged):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'candidate.mjs').write_bytes(staged[path])
            for name,(expr,expected) in zip(OTHER_CHECKS[suite],cases):
                try:
                    proc=run(root,['--input-type=module','-e',prefix+'\nconsole.log(JSON.stringify('+expr+'));'])
                    actual=json.loads(proc.stdout)
                    ok=proc.returncode==0 and json.dumps(actual,sort_keys=True)==json.dumps(expected,sort_keys=True)
                except (ValueError,OSError,TypeError): ok=False
                report['checks'][name]={'status':'PASS' if ok else 'FAIL','exit_code':0 if ok else 1,'executed':True}
        return {'status':'PASS' if all(c['status']=='PASS' for c in report['checks'].values()) else 'FAIL'}
    envelope={k:task[k] for k in ('task_id','nonce','revision','suite')}
    envelope['edits']=edits
    report['status']=dispatch(envelope,inv,{suite:set(approval['files'])},{suite:inspect})['status']
    return report
