import json
from qa_eligibility import provision,digest,write_private_new
from oauth_transport import private_read
from qa_live_review import PIN,REPO

def initialize(directory,raw,item,completed,reviewed_scope,confirmation):
    manifest,approvals=provision(raw,item,completed,reviewed_scope,confirmation)
    envelope={'schema':1,'repository':REPO,'pin':PIN,'catalog_sha256':digest(raw),'items':manifest['tasks'],'approvals':approvals}
    write_private_new(directory/'master-provisioned.json',envelope)
    return envelope

def load(directory,raw):
    obj=json.loads(private_read(directory/'master-provisioned.json'))
    if obj.get('schema')!=1 or obj.get('repository')!=REPO or obj.get('pin')!=PIN or obj.get('catalog_sha256')!=digest(raw): raise ValueError('master scope')
    from qa_master_import import manifest
    manifest(raw,obj['items'],obj['approvals'])
    return obj
