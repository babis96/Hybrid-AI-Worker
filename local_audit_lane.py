import json
from contextlib import closing
from qa_master_bootstrap import execute
from qa_eligibility import digest
from qa_inventory import PATHS,PIN
from qa_live_review import REPO
from oauth_transport import private_read

def approved(root,id,row):
    if id=='QBE-001-C':
        plan=json.loads(private_read(root/'audit-approvals'/'overlap-approval.json'))
        if set(plan)!={'id','report_sha256'} or plan['id']!=id: raise ValueError('overlap approval')
        if row!={'lane':'local-audit','repository':REPO,'files':['PRODUCT_MASTER_BACKLOG.md'],'approval_sha256':digest(plan)}: raise ValueError('overlap scope')
        return plan
    if id=='QBE-001-B':
        from qa_audit_progress import comparison_plan
        plan=comparison_plan()
        if json.loads(private_read(root/'audit-approvals'/'comparison-approval.json'))!=plan: raise ValueError('comparison approval')
        if row!={'lane':'local-audit','repository':REPO,'files':['PRODUCT_MASTER_BACKLOG.md'],'approval_sha256':digest(plan)}: raise ValueError('comparison scope')
        return plan
    if id!='QBE-001-A': raise ValueError('unsupported audit')
    proposal=json.loads(private_read(root/'audit-approvals'/'approval.json'))
    if proposal.get('repository')!=REPO or proposal.get('pin')!=PIN or proposal.get('scope')!='QBE-001-A-inventory-subset' or proposal.get('disclosure') is not False or proposal.get('delivery') is not False: raise ValueError('scope')
    if proposal.get('task',{}).get('id')!='QBE-001' or proposal['task'].get('dependencies')!=[]: raise ValueError('task')
    expected={'lane':'local-audit','repository':REPO,'files':list(PATHS),'approval_sha256':digest(proposal)}
    if row!=expected: raise ValueError('approval mismatch')
    return proposal

def admit(root,q):
    d=root/'audit-approvals'
    if not (d/'approval.json').exists(): return
    proposal=json.loads(private_read(d/'approval.json'))
    row={'lane':'local-audit','repository':REPO,'files':list(PATHS),'approval_sha256':digest(proposal)}
    approved(root,'QBE-001-A',row)
    from qa_audit_progress import import_inventory,comparison_plan
    with closing(q.connect()) as c:
        state=c.execute("SELECT state FROM backlog WHERE id='QBE-001-A'").fetchone()
    if state is None:
        if (d/'certificate.json').exists(): import_inventory(root,q,row)
        else: q.add_task('QBE-001-A',row)
    with closing(q.connect()) as c:
        passed=c.execute("SELECT state FROM backlog WHERE id='QBE-001-A'").fetchone()==('PASS',)
    if passed and (d/'comparison-approval.json').exists():
        b={'lane':'local-audit','repository':REPO,'files':['PRODUCT_MASTER_BACKLOG.md'],'approval_sha256':digest(comparison_plan())}
        approved(root,'QBE-001-B',b)
        q.add_task('QBE-001-B',b,deps=['QBE-001-A'])
    with closing(q.connect()) as c:
        passed_b=c.execute("SELECT state FROM backlog WHERE id='QBE-001-B'").fetchone()==('PASS',)
    if passed_b and (d/'overlap-approval.json').exists():
        plan=json.loads(private_read(d/'overlap-approval.json'))
        c_row={'lane':'local-audit','repository':REPO,'files':['PRODUCT_MASTER_BACKLOG.md'],'approval_sha256':digest(plan)}
        approved(root,'QBE-001-C',c_row)
        q.add_task('QBE-001-C',c_row,deps=['QBE-001-B'])

def run(root,id,row):
    proposal=approved(root,id,row)
    if id=='QBE-001-C':
        from qa_overlap_review import execute as overlap
        return overlap(root/'audit-approvals','APPROVE '+proposal['report_sha256'])
    if id=='QBE-001-B':
        from qa_audit_progress import run_comparison
        return run_comparison(root/'audit-approvals')
    return execute(root/'audit-approvals',proposal)
