import argparse,os,signal,subprocess,sys,tempfile,json,time
from pathlib import Path
from contextlib import closing
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
from certified_reuse import collect_certified
from safe_reuse import provision
from qa_eligibility import digest,write_private_new
from permission_reuse import PATH
import reuse_transaction as tx

def child(root,phase):
    q=ParallelBacklog(root/'queue.db')
    original=tx.atomic
    def crash(path,obj):
        if path.name=='transaction.json':
            if phase=='after': original(path,obj)
            os.kill(os.getpid(),signal.SIGKILL)
        return original(path,obj)
    tx.atomic=crash
    Orchestrator(q,{'local-reuse':lambda i,r:tx.execute(root,i,r,q)},root/'lock').tick('local-reuse')
    raise RuntimeError('crash not reached')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--confirmation')
    p.add_argument('--child',nargs=2)
    a=p.parse_args()
    if a.child: return child(Path(a.child[0]),a.child[1])
    report=collect_certified()
    approval=provision(report,a.confirmation)
    for phase in ('before','after'):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); id='CRASH-REUSE'
            d=root/'reuse-approvals'/id
            d.parent.mkdir(mode=0o700); d.mkdir(mode=0o700)
            write_private_new(d/'report.json',report)
            write_private_new(d/'approval.json',approval)
            row={'lane':'local-reuse','reuse':True,'repository':'babis96/QA-Workstation-','files':[PATH],'task':{'task_id':id},'evidence_sha256':digest(report)}
            q=ParallelBacklog(root/'queue.db'); q.add_task(id,row)
            r=subprocess.run([sys.executable,__file__,'--child',td,phase],timeout=180)
            assert r.returncode==-signal.SIGKILL
            assert q.interrupted()==[id]
            def forbidden(*args): raise AssertionError('unexpected replay')
            o=Orchestrator(q,{'local-reuse':forbidden},root/'lock',recover_result=lambda i,r,t:tx.recover(root,i,r,t))
            o.recover()
            with closing(q.connect()) as c:
                state=c.execute('SELECT state FROM backlog WHERE id=?',(id,)).fetchone()[0]
            assert state==('PASS' if phase=='after' else 'INTERRUPTED'),state
            assert not o.tick('local-reuse')
            print('CRASH_'+phase.upper()+': '+state,flush=True)
if __name__=='__main__': main()
