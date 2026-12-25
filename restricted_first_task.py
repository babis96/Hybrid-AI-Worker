import json,hashlib,sys,os
from pathlib import Path
from approved_scope import authorize
from oauth_transport import private_dir
from restricted_api import admit
from pinned_inventory import inventory
PIN='6f2c908afb9801bf97a327b93d3eb25e462fe884'
def plan():
    task=dict(task_id='HW-PROD-001',nonce='HW-PROD-001-V1',revision=1,repository='babis96/Hybrid-AI-Worker',branch='recovery/hw-5ecc585',commit=PIN,files=['real_dispatch.py'],suite='python-failure-class',objective='Modify only failure_class: reject present checks with non-dict type as infrastructure_or_unknown, preserve all existing behavior and pass all 17 acceptance cases.')
    digest=hashlib.sha256(json.dumps(task,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    approval={k:task[k] for k in ('repository','branch','commit','suite','files')}
    approval.update(task_sha256=digest,disclosure=True,delivery=False)
    return dict(lane='free-api',repository=task['repository'],files=task['files'],task=task,approval=approval,priority=100,dependencies=[])
def provision(root,repo,confirmation):
    row=plan(); task=row['task']; approval=row['approval']
    if confirmation!='APPROVE '+approval['task_sha256']: raise ValueError('explicit approval required')
    admit(row); authorize(task,approval)
    from pinned_workspace import workspace
    with workspace(repo,task,approval): pass
    inbox=root/'approved-inbox'; inbox.mkdir(mode=0o700,exist_ok=True)
    if inbox.is_symlink() or inbox.stat().st_uid!=os.getuid() or inbox.stat().st_mode&0o077: raise ValueError('unsafe inbox')
    fd=os.open(inbox/(task['task_id']+'.json'),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:
        json.dump(row,f); f.flush(); os.fsync(f.fileno())
if __name__=='__main__':
    if len(sys.argv)==1: print(json.dumps(plan(),indent=2))
    elif len(sys.argv)==3: provision(private_dir(),Path(sys.argv[1]),sys.argv[2])
    else: raise SystemExit('usage: restricted_first_task.py [repo APPROVAL]')
