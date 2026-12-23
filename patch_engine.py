from copy import deepcopy
from contracts import validate_task, result

def apply(task, document, patch):
    validate_task(task)
    if type(document) is not dict or type(patch) is not list or not 1<=len(patch)<=20:
        raise ValueError('invalid input')
    output=deepcopy(document)
    seen=set()
    for op in patch:
        if type(op) is not dict or set(op)!= {'op','key','value'} or op['op'] not in ('add','replace'):
            raise ValueError('invalid operation')
        key=op['key']
        if type(key) is not str or key not in task['allowed_keys'] or key in seen:
            raise ValueError('blocked key')
        value=op['value']
        if type(value) not in (str,int,bool,type(None)) or (type(value) is str and len(value)>4096) or (type(value) is int and abs(value)>2**53-1):
            raise ValueError('invalid value')
        if (key in output)!=(op['op']=='replace'):
            raise ValueError('precondition failed')
        seen.add(key)
        output[key]=value
    return output,result(task,'PROPOSED',len(seen))
