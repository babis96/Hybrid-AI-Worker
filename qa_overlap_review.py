from qa_eligibility import digest,write_private_new
from qa_audit_progress import PINS
from qa_branch_compare import verify
from oauth_transport import private_read
import json

def collect(directory,verifier=verify):
    report=json.loads(private_read(directory/'comparison.json'))
    cert=json.loads(private_read(directory/'comparison-certificate.json'))
    if cert!=verifier(report,PINS): raise ValueError('comparison evidence')
    paths={}
    for pair,groups in report['pairs'].items():
        for category in ('changed','left_only','right_only'):
            for path in groups[category]:
                paths.setdefault(path,[]).append({'pair':pair,'category':category})
    return {'scope':'QBE-001-C-overlap-inventory','comparison_sha256':digest(report),'review_required':paths,'parent_certified':False}

def execute(directory,confirmation):
    report=collect(directory)
    if confirmation!='APPROVE '+digest(report): raise ValueError('review approval required')
    write_private_new(directory/'overlap-review.json',report)
    return {'status':'PASS','scope':report['scope'],'evidence_sha256':digest(report),'parent_certified':False}
