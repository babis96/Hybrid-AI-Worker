from qa_eligibility import digest,write_private_new
from oauth_transport import private_read
import json,re

def validate(row):
    t=row['cp']
    if row['lane']!='scheduled' or row['repository']!='babis96/QA-Workstation-' or not re.fullmatch('[0-9a-f]{40}',row['commit']): raise ValueError('scope')
    if not re.fullmatch('[A-Za-z0-9_-]{1,80}',t['id']): raise ValueError('id')
    if row['files']!=[t['path']]: raise ValueError('files')
    for path in (t['path'],t['test']):
        if any(x in ('','.','..','.git') for x in path.split('/')): raise ValueError('path')
    return {'row_sha256':digest(row),'disclosure':True,'delivery':False}

def provision(directory,row,confirmation):
    approval=validate(row)
    if confirmation!='APPROVE '+approval['row_sha256']: raise ValueError('explicit approval required')
    write_private_new(directory/(row['cp']['id']+'.json'),approval)

def authorize(directory,row):
    expected=validate(row)
    actual=json.loads(private_read(directory/(row['cp']['id']+'.json')))
    if actual!=expected or actual.get('disclosure') is not True or actual.get('delivery') is not False: raise ValueError('approval mismatch')
    return row
