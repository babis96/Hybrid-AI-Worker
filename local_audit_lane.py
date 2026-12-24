import json
from contextlib import closing
from qa_master_bootstrap import execute
from qa_eligibility import digest
from qa_inventory import PATHS,PIN
from qa_live_review import REPO
from oauth_transport import private_read

def approved(root,id,row):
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
    with closing(q.connect()) as c:
        if c.execute("SELECT 1 FROM backlog WHERE id='QBE-001-A'").fetchone(): return
    q.add_task('QBE-001-A',row)

def run(root,id,row):
    proposal=approved(root,id,row)
    return execute(root/'audit-approvals',proposal)
