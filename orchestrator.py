import threading,time
try:
    import fcntl
except ImportError:
    fcntl=None
    import msvcrt
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from parallel_backlog import ParallelBacklog,LANES
from worker_diagnostics import exception_code

class Orchestrator:
    def __init__(self,queue,handlers,lock_path,recover_result=None,lane_limits=None):
        if not set(handlers)<=set(LANES): raise ValueError('unknown lane')
        limits = dict(lane_limits or {})
        if not set(limits)<=set(handlers): raise ValueError('unknown lane limit')
        for lane, value in limits.items():
            if type(value) is not int or value not in ((1,2) if lane=='free-api' else (1,)):
                raise ValueError('invalid lane limit')
        self.queue=queue
        self.handlers=handlers
        self.lock_path=lock_path
        self.recover_result=recover_result
        self.lane_limits={lane:limits.get(lane,1) for lane in handlers}
    def recover(self):
        # Unknown external side effects must never be replayed automatically.
        for id in self.queue.interrupted():
            if self.recover_result is not None:
                with closing(self.queue.connect()) as c:
                    row=c.execute("SELECT token,payload FROM backlog WHERE id=? AND state='RUNNING'",(id,)).fetchone()
                if row:
                    import json
                    try:
                        result=self.recover_result(id,json.loads(row[1]),row[0])
                        if result is not None and self.queue.finish(id,row[0],result): continue
                    except Exception: pass
            self.queue.quarantine(id)
    def tick(self,lane):
        handler=self.handlers[lane]
        claim=self.queue.claim_lane(lane)
        if claim is None: return False
        id,payload,token=claim
        try:
            result=handler(id,payload)
            if not self.queue.finish(id,token,result): raise ValueError('reservation lost')
        except Exception as exc:
            self.queue.quarantine(id, exception_code(exc))
            return False
        return True
    def serve(self,stop,interval=10,admit=None):
        if not self.handlers: raise ValueError('no handlers')
        if interval<1: raise ValueError('interval')
        with open(self.lock_path,'a') as lock:
            if fcntl is not None:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            else:
                lock.seek(0); msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            self.recover()
            def loop(lane):
                while not stop.is_set():
                    self.tick(lane)
                    stop.wait(interval)
            with ThreadPoolExecutor(max_workers=sum(self.lane_limits.values())) as pool:
                futures=[pool.submit(loop,lane) for lane in self.handlers
                         for _ in range(self.lane_limits[lane])]
                try:
                    while not stop.wait(1):
                        if admit is not None: admit()
                        for f in futures:
                            if stop.is_set(): break
                            if f.done(): f.result(); raise RuntimeError('lane stopped')
                finally: stop.set()
