import json,subprocess,tempfile,hashlib,os
from pathlib import Path
from qa_semantic_review import source
from qa_eligibility import digest,write_private_new
PATH='lib/onboarding/permission-guard.mjs'
PINS={'baseline':'7ed562bb792367c16c128a0ea06f5dbd91220286','candidate':'c4c88382943fa348317e465a4f198e2d6df827ed'}
BLOBS={'baseline':'0ea050c528a3637618f768c9a2776ca8eba22bfb','candidate':'af4a7d13bb2d1b9ebacb0ab2bb3df2452726d91e'}
CASES=set('valid invalid-expiry missing-expiry expired revoked foreign-origin post unknown-method head cart checkout'.split())
def valid(r):
    return isinstance(r,dict) and set(r)==CASES and all(type(v) is bool for v in r.values())
def decision(b,c):
    if not valid(b) or not valid(c): return 'REVIEW'
    if all(c.values()) and not all(b.values()): return 'REUSE'
    if not all(c.values()) and not all(b.values()): return 'REPAIR'
    return 'REVIEW'
def probe(raw):
    harness=Path(__file__).with_name('permission_contract.mjs').read_bytes()
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        (p/'candidate.mjs').write_bytes(raw)
        (p/'probe.mjs').write_bytes(harness)
        r=subprocess.run(['node','--input-type=module','-e',"import('./probe.mjs')"],cwd=td,env={'PATH':os.defpath,'HOME':td},capture_output=True,timeout=10)
        if r.returncode or len(r.stdout)>8192: raise ValueError('probe failed')
        result=json.loads(r.stdout)
        if not valid(result): raise ValueError('incomplete probe')
        return result
def collect(runner=None):
    if runner is None: runner=probe
    results={}
    for role,pin in PINS.items():
        raw,sha=source(pin,PATH)
        if sha!=BLOBS[role]: raise ValueError('unreviewed blob')
        results[role]=runner(raw)
    return {'pins':PINS,'blobs':BLOBS,'suite_sha256':hashlib.sha256(Path(__file__).with_name('permission_contract.mjs').read_bytes()).hexdigest(),'results':results,'decision':decision(results['baseline'],results['candidate']),'parent_certified':False}
def proposal(report,reference):
    if report!=reference or report['decision']!=decision(report['results']['baseline'],report['results']['candidate']): raise ValueError('evidence')
    return {'kind':'local-review','decision':report['decision'],'evidence_sha256':digest(report),'approved':False,'executable':False}
if __name__=='__main__':
    import sys
    r=collect()
    p=proposal(r,collect())
    write_private_new(Path(sys.argv[1])/'permission-review.json',{'report':r,'proposal':p})
    print(json.dumps({'decision':r['decision'],'passed':{k:sum(v.values()) for k,v in r['results'].items()},'total':len(CASES),'proposal':p},indent=2))
