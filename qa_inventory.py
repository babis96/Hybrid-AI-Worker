import hashlib,json,re,subprocess
from qa_live_review import PIN,REPO
from qa_eligibility import digest

PATHS=('package.json','lib/gate-report.cjs','lib/onboarding/permission-guard.mjs','dashboard/privacy-guard.mjs')
def get(endpoint):
    return json.loads(subprocess.check_output(['gh','api','--method','GET',endpoint],timeout=30))
def collect():
    import base64
    files={}
    for path in PATHS:
        obj=get(f'repos/{REPO}/contents/{path}?ref={PIN}')
        raw=base64.b64decode(obj['content'])
        if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=obj['sha']: raise ValueError('blob')
        source=raw.decode('utf-8-sig')
        files[path]={'sha':obj['sha'],'interfaces':sorted(set(re.findall(r'(?:export function|function)\s+(\w+)',source)))}
        if path=='package.json': files[path]['interfaces']=sorted(json.loads(source)['scripts'])
    branches={}
    for page in range(1,21):
        rows=get(f'repos/{REPO}/branches?per_page=100&page={page}')
        for row in rows: branches[row['name']]=row['commit']['sha']
        if len(rows)<100: break
    else: raise ValueError('branch inventory incomplete')
    return {'pin':PIN,'files':files,'branches':branches}
def verify(report,reference):
    if report!=reference or report.get('pin')!=PIN: raise ValueError('evidence mismatch')
    if set(report['files'])!=set(PATHS) or not report['branches']: raise ValueError('coverage')
    for row in report['files'].values():
        if not re.fullmatch('[0-9a-f]{40}',row['sha']) or not row['interfaces']: raise ValueError('interface evidence')
    if any(not re.fullmatch('[0-9a-f]{40}',v) for v in report['branches'].values()): raise ValueError('branch pin')
    return {'status':'PASS','scope':'QBE-001-inventory-subset','evidence_sha256':digest(report),'parent_certified':False}

def decompose():
    return [
      {'id':'QBE-001-A','kind':'read-only','dependencies':[],'objective':'Inventory pinned source interfaces and branch heads'},
      {'id':'QBE-001-B','kind':'review','dependencies':['QBE-001-A'],'objective':'Compare branch interfaces and source design acceptance'},
      {'id':'QBE-001-C','kind':'review','dependencies':['QBE-001-B'],'objective':'Resolve overlap evidence and certify complete parent scope'}]

if __name__=='__main__':
    report=collect()
    print(json.dumps({'inventory':report,'plan':decompose(),'parent_certified':False},indent=2))
