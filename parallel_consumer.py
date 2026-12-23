def run_scheduled(queue,consume):
    claim=queue.claim_lane('scheduled')
    if claim is None: return None
    id,p,token=claim
    try:
        result=consume(p)
        if not queue.finish(id,token,result): raise ValueError('reservation lost')
        return result
    except BaseException:
        queue.quarantine(id)
        raise
