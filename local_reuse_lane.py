import re
from safe_reuse import private_json,provision
from qa_eligibility import digest
from permission_reuse import PATH

def authorize_local(root,id,row):
    if not re.fullmatch('[A-Za-z0-9_-]{1,80}',id): raise ValueError('id')
    if row!={'lane':'local-reuse','reuse':True,'repository':'babis96/QA-Workstation-','files':[PATH],'task':{'task_id':id},'evidence_sha256':row.get('evidence_sha256')}: raise ValueError('scope')
    if not re.fullmatch('[0-9a-f]{64}',row['evidence_sha256']): raise ValueError('digest')
    directory=root/'reuse-approvals'/id
    if (directory/'revoked').exists() or (directory/'revoked').is_symlink(): raise ValueError('revoked')
    report=private_json(directory/'report.json')
    approval=private_json(directory/'approval.json')
    if digest(report)!=row['evidence_sha256'] or approval!=provision(report,'APPROVE '+digest(report)): raise ValueError('approval')
    return report,approval

def execute_local(root,id,row,backend=None):
    report,approval=authorize_local(root,id,row)
    if backend is None: raise ValueError('sandbox backend unavailable')
    result=backend(id,report,approval)
    authorize_local(root,id,row)
    if result.get('status')!='PASS' or result.get('evidence_sha256')!=digest(report) or result.get('gemini_calls')!=0 or result.get('delivery') is not False: raise ValueError('invalid receipt')
    return result
