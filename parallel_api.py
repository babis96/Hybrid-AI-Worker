from approved_scope import authorize
from real_dispatch import execute
def run_api(queue,root,db,provider,runner,free_confirmed=False,daily_limit=2):
    if free_confirmed is not True: raise ValueError('free tier not confirmed')
    claim=queue.claim_lane('free-api')
    if claim is None: return None
    id,p,token=claim
    try:
        task=p['task']; approval=p['approval']
        if task['repository']!=p['repository'] or task['files']!=p['files']: raise ValueError('scope mismatch')
        authorize(task,approval)
        result=execute(task,approval,root,db,provider,runner,free_confirmed=True,daily_limit=daily_limit)
        if not queue.finish(id,token,result): raise ValueError('reservation lost')
        return result
    except Exception:
        queue.quarantine(id)
        raise
