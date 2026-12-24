import argparse,tempfile
from pathlib import Path
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
from shared_budget import reserve
from certified_reuse import collect_certified
from safe_reuse import provision
from qa_eligibility import digest,write_private_new
from permission_reuse import PATH
from reuse_transaction import execute,recover,revoke
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--confirmation',required=True)
    a=p.parse_args()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        id='LIVE-REUSE-001'
        d=root/'reuse-approvals'/id
        d.parent.mkdir(mode=0o700); d.mkdir(mode=0o700)
        report=collect_certified()
        approval=provision(report,a.confirmation)
        write_private_new(d/'report.json',report)
        write_private_new(d/'approval.json',approval)
        row={'lane':'local-reuse','reuse':True,'repository':'babis96/QA-Workstation-','files':[PATH],'task':{'task_id':id},'evidence_sha256':digest(report)}
        db=root/'ledger.db'
        assert reserve(db,'exhaust',daily_limit=1)
        assert not reserve(db,'blocked',daily_limit=1)
        q=ParallelBacklog(root/'queue.db')
        q.add_task(id,row)
        o=Orchestrator(q,{'local-reuse':lambda i,r:execute(root,i,r,q)},root/'lock',recover_result=lambda i,r,t:recover(root,i,r,t))
        assert o.tick('local-reuse')
        q.add_task(id,row)
        assert not o.tick('local-reuse')
        assert q.completed()[0][1]['gemini_calls']==0
        revoke(root,id,row)
        try: recover(root,id,row,'invalid')
        except ValueError: pass
        else: raise RuntimeError('revocation failed')
        print('LIVE_REUSE_EXHAUSTED_QUOTA: PASS')
if __name__=='__main__': main()
