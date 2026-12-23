import hashlib,json
from targeted_patch import expand
def dispatch(task,inventory,policy,runners):
    if set(task)!={'task_id','nonce','revision','suite','edits'}: raise ValueError('task schema')
    suite=task['suite']
    if suite not in policy or suite not in runners: raise ValueError('suite not approved')
    if not isinstance(task['edits'],list) or not 1<=len(task['edits'])<=8: raise ValueError('edits')
    staged=dict(inventory); changed=set()
    for e in task['edits']:
        if set(e)!={'path','before_sha256','old','new'}: raise ValueError('edit schema')
        p=e['path']
        if p not in policy[suite] or p not in inventory or p in changed: raise ValueError('path policy')
        raw=inventory[p]
        if hashlib.sha256(raw).hexdigest()!=e['before_sha256']: raise ValueError('stale source')
        staged[p]=expand(raw.decode(),e['old'],e['new']).encode()
        changed.add(p)
    result=runners[suite](staged)
    if result.get('status') not in ('PASS','FAIL'): raise ValueError('runner result')
    return {'task_id':task['task_id'],'nonce':task['nonce'],'revision':task['revision'],'suite':suite,'changed_files':sorted(changed),'result':result,'status':result['status']}
