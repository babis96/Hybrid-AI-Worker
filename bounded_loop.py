import fcntl,time,multiprocessing
from pathlib import Path
from task_router import step
def run(backlog,routes,max_tasks=10,max_seconds=60):
    if type(max_tasks) is not int or not 1<=max_tasks<=100 or type(max_seconds) is not int or not 1<=max_seconds<=600: raise ValueError('invalid bounds')
    deadline=time.monotonic()+max_seconds
    results=[]
    with open(str(Path(backlog.path).resolve())+'.worker.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        recovered=backlog.interrupted()
        for id in recovered: backlog.quarantine(id)
        while len(results)<max_tasks and time.monotonic()<deadline:
            ctx=multiprocessing.get_context('fork')
            recv,send=ctx.Pipe(False)
            def child():
                recv.close()
                try: send.send(step(backlog,routes))
                finally: send.close()
            p=ctx.Process(target=child)
            p.start(); send.close()
            try:
                if not recv.poll(max(0,deadline-time.monotonic())):
                    p.kill(); p.join()
                    for id in backlog.interrupted(): backlog.quarantine(id)
                    return {'reason':'TIMEOUT','results':results,'recovered':recovered}
                try: result=recv.recv()
                except EOFError:
                    p.join()
                    for id in backlog.interrupted(): backlog.quarantine(id)
                    return {'reason':'CRASH','results':results,'recovered':recovered}
                p.join(max(0,deadline-time.monotonic()))
                if p.is_alive(): p.kill(); p.join()
                if result is None: return {'reason':'IDLE','results':results,'recovered':recovered}
                results.append(result)
            finally:
                recv.close()
                if p.is_alive(): p.kill(); p.join()
        return {'reason':'BOUND','results':results,'recovered':recovered}
