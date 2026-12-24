import fcntl,threading,time
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from parallel_backlog import ParallelBacklog,LANES

class Orchestrator:
    def __init__(self,queue,handlers,lock_path,recover_result=None,recover_ledger=None):
        if not set(handlers)<=set(LANES): raise ValueError('unknown lane')
        self.queue=queue
        self.handlers=handlers
        self.lock_path=lock_path
        self.recover_result=recover_result
        self.recover_ledger=recover_ledger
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
            import sys, traceback
            print(f'ORCH_ERR {id}: {type(exc).__name__}: {exc}', file=sys.stderr, flush=True)
            traceback.print_exc(file=sys.stderr)
            self.queue.quarantine(id)
            return False
        return True
    def serve(self,stop,interval=10,admit=None):
        if interval<1: raise ValueError('interval')
        with open(self.lock_path,'a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.recover()
            if self.recover_ledger is not None: self.recover_ledger()
            if admit is not None: admit()
            def loop(lane):
                while not stop.is_set():
                    self.tick(lane)
                    stop.wait(interval)
            with ThreadPoolExecutor(max_workers=max(1,len(self.handlers))) as pool:
                futures=[pool.submit(loop,lane) for lane in self.handlers]
                try:
                    while not stop.wait(1):
                        if self.recover_ledger is not None: self.recover_ledger()
                        if admit is not None: admit()
                        for f in futures:
                            if f.done(): f.result(); raise RuntimeError('lane stopped')
                finally: stop.set()
