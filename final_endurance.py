import argparse,tempfile,threading,time
from pathlib import Path
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
from shared_budget import reserve
def main():
    p=argparse.ArgumentParser(); p.add_argument('--seconds',type=int,default=60); a=p.parse_args()
    if not 10<=a.seconds<=86400: raise ValueError('duration')
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); q=ParallelBacklog(root/'queue.db'); db=root/'ledger.db'
        assert reserve(db,'exhaust',daily_limit=1)
        assert not reserve(db,'blocked',daily_limit=1)
        stop=threading.Event(); calls=[]; start=time.monotonic()
        def handler(i,r):
            calls.append(i); return {'status':'PASS','fixture':True}
        def admit():
            q.add_task(str(len(calls)),{'lane':'local-reuse','repository':'fixture','files':['x']})
        timer=threading.Timer(a.seconds,stop.set); timer.start()
        try: Orchestrator(q,{'local-reuse':handler},root/'lock').serve(stop,interval=1,admit=admit)
        finally: timer.cancel()
        assert time.monotonic()-start>=a.seconds-1
        assert len(calls)>=a.seconds//3 and len(set(calls))==len(calls)
        assert len(q.completed())==len(calls)
        print('OFFLINE_ENDURANCE_PASS',len(calls),'tasks',round(time.monotonic()-start,2),'seconds')
if __name__=='__main__': main()
