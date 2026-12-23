import fcntl,time
from pathlib import Path
from task_router import step
def run(backlog,routes,max_tasks=10,max_seconds=60):
    if type(max_tasks) is not int or not 1<=max_tasks<=100 or type(max_seconds) is not int or not 1<=max_seconds<=600: raise ValueError('invalid bounds')
    deadline=time.monotonic()+max_seconds
    results=[]
    with open(str(Path(backlog.path).resolve())+'.worker.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while len(results)<max_tasks and time.monotonic()<deadline:
            result=step(backlog,routes)
            if result is None: return {'reason':'IDLE','results':results}
            results.append(result)
        return {'reason':'BOUND','results':results}
