import json
from task_policy import plan,validate_patch
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError('duplicate key')
        out[k]=v
    return out
def generate(task,inventory,policy,provider,reserve,*,approved_disclosure=False):
    p=plan(task,inventory,policy)
    if approved_disclosure is not True: raise ValueError('disclosure approval required')
    payload=json.dumps({'objective':task['objective'],'files':[{'path':k,'before_sha256':v,'source':inventory[k].decode()} for k,v in p['sources'].items()]})
    if len(payload.encode())>262144: raise ValueError('prompt budget')
    if reserve(task) is not True: raise ValueError('budget denied')
    raw=provider(payload)
    if not isinstance(raw,str) or len(raw.encode())>262144: raise ValueError('response budget')
    patch=json.loads(raw,object_pairs_hook=unique)
    validate_patch(p,patch,inventory)
    return patch
