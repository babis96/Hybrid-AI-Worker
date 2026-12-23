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
