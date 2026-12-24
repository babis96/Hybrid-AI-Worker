import re
def validate_task(t):
    if type(t) is not dict or set(t)!= {'task_id','nonce','revision','allowed_keys'}:
        raise ValueError('invalid envelope')
    for k in ('task_id','nonce'):
        if type(t[k]) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',t[k]):
            raise ValueError('invalid identity')
    if type(t['revision']) is not int or t['revision']<1:
        raise ValueError('invalid revision')
    keys=t['allowed_keys']
    if type(keys) is not list or not 1<=len(keys)<=20 or any(type(k) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',k) for k in keys) or len(set(keys))!=len(keys):
        raise ValueError('invalid keys')
    return t

def result(t, status, changes):
    validate_task(t)
    if status not in ('PROPOSED','REJECTED') or type(changes) is not int or not 0<=changes<=20 or (status=='REJECTED' and changes):
        raise ValueError('invalid result')
    return {k:t[k] for k in ('task_id','nonce','revision')} | {'status':status,'changes':changes,'tests_executed':False}
