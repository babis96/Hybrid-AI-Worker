import hashlib,json,os,stat
from pathlib import Path
from approved_scope import authorize
from qa_master_import import manifest

SCOPES={
 'node-privacy':['dashboard/privacy-guard.mjs'],
 'node-permission':['lib/onboarding/permission-guard.mjs'],
 'node-pricing':['lib/onboarding/pricing-rules.mjs'],
}
def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def eligibility(candidate,completed,reviewed_scope):
    if candidate['status']!='UNVERIFIED': return 'status'
    if not set(candidate['dependencies'])<=set(completed): return 'prerequisite'
    if reviewed_scope is None: return 'missing reviewed acceptance scope'
    if reviewed_scope.get('full_acceptance_verified') is not True: return 'partial acceptance'
    if reviewed_scope.get('suite') not in SCOPES: return 'unsupported scope'
    if reviewed_scope.get('files')!=SCOPES[reviewed_scope['suite']]: return 'unsupported scope'
    return 'eligible'

def provision(raw,item,completed,reviewed_scope,confirmation):
    from qa_master_import import candidates
    t=item['task']; c=candidates(raw)[t['task_id']]
    if eligibility(c,completed,reviewed_scope)!='eligible': raise ValueError('ineligible')
    if t['files']!=reviewed_scope['files'] or t['suite']!=reviewed_scope['suite']: raise ValueError('scope mismatch')
    if confirmation!='APPROVE '+digest(item): raise ValueError('explicit confirmation required')
    a={k:t[k] for k in ('repository','branch','commit','suite','files')}
    a.update(task_sha256=digest(t),manifest_item_sha256=digest(item),disclosure=True,delivery=False)
    authorize(t,a)
    approvals={t['task_id']:a}
    return manifest(raw,[item],approvals),approvals

def write_private_new(path,value):
    path=Path(path)
    s=path.parent.stat()
    if path.parent.is_symlink() or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700: raise ValueError('private directory required')
    data=json.dumps(value,sort_keys=True,indent=2)+'\n'
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'w') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
