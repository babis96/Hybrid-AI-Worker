from quality_gate import evaluate
def step(backlog,routes):
    claim=backlog.claim()
    if claim is None: return None
    id,payload,token=claim
    try:
        if type(payload) is not dict or set(payload)!={'suite','input'} or payload['suite'] not in routes: raise ValueError('unsupported task')
        prepare,acceptance,adversarial=routes[payload['suite']]
        staged=prepare(payload['input'])
        backlog.checkpoint(id,token,'PREPARED')
        def checked(stage,runner):
            def invoke(s):
                result=runner(s)
                backlog.checkpoint(id,token,stage)
                return result
            return invoke
        result=evaluate(staged,checked('ACCEPTANCE',acceptance),checked('ADVERSARIAL',adversarial))
    except Exception:
        result={'status':'FAIL','reason':'execution rejected'}
    if not backlog.finish(id,token,result): raise RuntimeError('lost reservation')
    return id,result
