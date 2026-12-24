"""Read-only, narrow package-script proposal validator. No network or execution."""
import hashlib,json,re
def propose(task, fetch, allowed):
    if set(task)!={'scope','task_id','nonce','revision','repository','branch','path','blob_sha','objective','patch'} or task['scope']!='github-proposal': raise ValueError('envelope')
    repo,branch,path=(task[k] for k in ('repository','branch','path'))
    if (repo,branch,path) not in allowed or branch.lower() in ('main','master') or path!='package.json': raise ValueError('scope')
    if not re.fullmatch('[0-9a-f]{40}',task['blob_sha']): raise ValueError('sha')
    raw=fetch(repo,branch,path)
    if type(raw) is not bytes or len(raw)>100000: raise ValueError('size')
    sha=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    if sha!=task['blob_sha']: raise ValueError('stale blob')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    doc=json.loads(raw,object_pairs_hook=unique)
    patch=[{'op':'add','path':'/scripts/test:list','value':'playwright test --list'}]
    if task['patch']!=patch or doc['scripts'].get('test')!='playwright test' or 'test:list' in doc['scripts']: raise ValueError('unsupported proposal')
    return {'status':'PROPOSED','task_id':task['task_id'],'nonce':task['nonce'],'revision':task['revision'],'blob_sha':sha,'patch':patch,'tests_executed':False}
