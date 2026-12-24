import json
from scheduled_trial import TASK
PREFIX='HW31_PROPOSAL:HW-SCHEDULED-001 '
def parse(raw):
    if len(raw.encode())>4096 or not raw.startswith(PREFIX): raise ValueError('proposal envelope')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    p=json.loads(raw[len(PREFIX):],object_pairs_hook=unique)
    if type(p) is not dict or set(p)!={'task_id','nonce','revision','source_sha256','replacement'}: raise ValueError('shape')
    if type(p['revision']) is not int or any(p[k]!=TASK[k] for k in ('task_id','nonce','revision','source_sha256')): raise ValueError('identity')
    if type(p['replacement']) is not str or len(p['replacement'])>512: raise ValueError('replacement')
    return p
