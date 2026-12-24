import json
from contextlib import closing
from qa_inventory import verify
from qa_branch_compare import compare,verify as verify_comparison
from qa_eligibility import digest,write_private_new
from oauth_transport import private_read
from local_audit_lane import approved
PINS={'competitive':'c4c88382943fa348317e465a4f198e2d6df827ed','business':'dead6dbab373bf4fe183007859336e487559aacb','continuous':'7ed562bb792367c16c128a0ea06f5dbd91220286','integration':'a93e10f9fb6cc7de15c367dc1a19120f0a1d40fa'}
KNOWN='28f7f0f591972e7b3f229664cb7bc53886801603be48f971022699e15dae6d04'

def import_inventory(root,q,row):
    approved(root,'QBE-001-A',row)
    d=root/'audit-approvals'
    report=json.loads(private_read(d/'inventory.json'))
    cert=json.loads(private_read(d/'certificate.json'))
    if digest(report)!=KNOWN or cert!=verify(report,report): raise ValueError('inventory evidence')
    raw=json.dumps(row,sort_keys=True,allow_nan=False)
    result=json.dumps(cert,sort_keys=True,allow_nan=False)
    with closing(q.connect()) as c:
        c.execute('BEGIN IMMEDIATE')
        existing=c.execute("SELECT payload,state,result FROM backlog WHERE id='QBE-001-A'").fetchone()
        if existing:
            if existing!=(raw,'PASS',result): raise ValueError('existing audit conflict')
        else:
            c.execute("INSERT INTO backlog VALUES(?,?,0,'[]','PASS',NULL,?)",('QBE-001-A',raw,result))
        c.commit()
    return cert

def comparison_plan():
    return {'id':'QBE-001-B','pins':PINS,'dependency':'QBE-001-A','disclosure':False,'delivery':False}

def run_comparison(directory):
    plan=comparison_plan()
    if json.loads(private_read(directory/'comparison-approval.json'))!=plan: raise ValueError('comparison approval')
    report=compare(PINS)
    cert=verify_comparison(report,PINS)
    write_private_new(directory/'comparison.json',report)
    write_private_new(directory/'comparison-certificate.json',cert)
    return cert
