import fcntl,time,multiprocessing,os,signal,ctypes

def kill_group(p):
    try: os.killpg(p.pid,signal.SIGKILL)
    except ProcessLookupError:
        if p.is_alive(): p.kill()
    p.join()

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
            parent=os.getpid()
            def child():
                os.setsid()
                libc=ctypes.CDLL(None,use_errno=True)
                if libc.prctl(1,signal.SIGKILL,0,0,0)!=0 or os.getppid()!=parent: os._exit(125)
                recv.close()
                try: send.send(step(backlog,routes))
                finally: send.close()
            p=ctx.Process(target=child)
            p.start(); send.close()
            try:
                if not recv.poll(max(0,deadline-time.monotonic())):
                    kill_group(p)
                    for id in backlog.interrupted(): backlog.quarantine(id)
                    return {'reason':'TIMEOUT','results':results,'recovered':recovered}
                try: result=recv.recv()
                except EOFError:
                    kill_group(p)
                    for id in backlog.interrupted(): backlog.quarantine(id)
                    return {'reason':'CRASH','results':results,'recovered':recovered}
                p.join(max(0,deadline-time.monotonic()))
                if p.is_alive(): kill_group(p)
                if result is None: return {'reason':'IDLE','results':results,'recovered':recovered}
                results.append(result)
            finally:
                recv.close()
                if p.is_alive(): kill_group(p)
        return {'reason':'BOUND','results':results,'recovered':recovered}
