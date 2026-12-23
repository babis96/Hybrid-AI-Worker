import json
def deliver_completed(backlog,store):
    delivered=[]
    for id,result in backlog.completed():
        marker='HW28_RESULT:'+id
        line=marker+' '+json.dumps(result,sort_keys=True,allow_nan=False)
        store.ensure_line('inbox',marker,line)
        store.ensure_line('log',marker,marker+' '+result['status'])
        delivered.append(id)
    return delivered

def ingest(backlog,store,routes):
    raw=store.pending()
    if not raw: return None
    if len(raw.encode())>65536: raise ValueError('pending size')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    task=json.loads(raw,object_pairs_hook=unique)
    if type(task) is not dict or set(task)!={'id','scope','suite','input','priority','deps'} or task['scope']!='synthetic-backlog' or task['suite'] not in routes: raise ValueError('unsupported pending task')
    import re
    if not isinstance(task['id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',task['id']): raise ValueError('identity')
    if not isinstance(task['deps'],list) or any(not isinstance(d,str) for d in task['deps']): raise ValueError('dependencies')
    backlog.add(task['id'],{'suite':task['suite'],'input':task['input']},task['priority'],task['deps'])
    store.clear_if_equal(raw)
    return task['id']
