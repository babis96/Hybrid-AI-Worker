from quality_gate import evaluate
def step(backlog,routes):
    claim=backlog.claim()
    if claim is None: return None
    id,payload,token=claim
    try:
        if type(payload) is not dict or set(payload)!={'suite','input'} or payload['suite'] not in routes: raise ValueError('unsupported task')
        prepare,acceptance,adversarial=routes[payload['suite']]
        staged=prepare(payload['input'])
        result=evaluate(staged,acceptance,adversarial)
    except Exception:
        result={'status':'FAIL','reason':'execution rejected'}
    if not backlog.finish(id,token,result): raise RuntimeError('lost reservation')
    return id,result
