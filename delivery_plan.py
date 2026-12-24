import hashlib,json,re
from approved_scope import authorize
from targeted_patch import expand
def plan(task,approval,result,inventory):
    authorize(task,approval)
    if approval.get('delivery') is not True: raise ValueError('delivery not approved')
    if not re.fullmatch(r'implementation/[A-Za-z0-9_-]+',task['branch']): raise ValueError('delivery branch')
    if result.get('status')!='PASS' or any(result.get(k)!=task[k] for k in ('task_id','nonce','revision','suite')): raise ValueError('result identity')
    edits=result['edits']
    if not isinstance(edits,list) or not 1<=len(edits)<=8: raise ValueError('edits')
    files={}
    for e in edits:
        p=e['path']
        if p in files or p not in task['files'] or p not in inventory: raise ValueError('path')
        raw=inventory[p]
        if hashlib.sha256(raw).hexdigest()!=e['before_sha256']: raise ValueError('stale source')
        files[p]=expand(raw.decode(),e['old'],e['new'])
    if sorted(files)!=result['changed_files']: raise ValueError('changed files')
    digest=hashlib.sha256(json.dumps({'task':task,'files':files},sort_keys=True).encode()).hexdigest()
    return {'repository':task['repository'],'branch':task['branch'],'parent':task['commit'],'files':files,'identity':digest,'message':'Hybrid Worker '+digest+' [skip ci]'}
