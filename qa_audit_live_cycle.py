import argparse,json
from pathlib import Path
from qa_audit_progress import import_inventory,comparison_plan,run_comparison
from qa_eligibility import digest,write_private_new
from qa_inventory import PATHS
from qa_live_review import REPO
from oauth_transport import private_read
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('workspace',type=Path)
    parser.add_argument('--approve-comparison',required=True)
    args=parser.parse_args()
    plan=comparison_plan()
    if args.approve_comparison!='APPROVE '+digest(plan): raise ValueError('comparison approval')
    root=args.workspace
    d=root/'audit-approvals'; d.mkdir(mode=0o700)
    for name in ('approval.json','inventory.json','certificate.json'):
        write_private_new(d/name,json.loads(private_read(args.source/name)))
    proposal=json.loads(private_read(d/'approval.json'))
    q=ParallelBacklog(root/'queue.db')
    row={'lane':'local-audit','repository':REPO,'files':list(PATHS),'approval_sha256':digest(proposal)}
    a=import_inventory(root,q,row)
    write_private_new(d/'comparison-approval.json',plan)
    b={'lane':'local-audit','repository':REPO,'files':['PRODUCT_MASTER_BACKLOG.md'],'approval_sha256':digest(plan)}
    q.add_task('QBE-001-B',b,deps=['QBE-001-A'])
    def handler(id,payload):
        if id!='QBE-001-B' or payload!=b: raise ValueError('scope')
        return run_comparison(d)
    o=Orchestrator(q,{'local-audit':handler},root/'service.lock')
    if not o.tick('local-audit') or o.tick('local-audit'): raise ValueError('audit execution')
    results=dict(q.completed())
    if set(results)!={'QBE-001-A','QBE-001-B'} or any(r['status']!='PASS' or r['parent_certified'] is not False for r in results.values()): raise ValueError('certificate')
    print(json.dumps(results))
if __name__=='__main__': main()
