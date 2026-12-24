import json,re,hashlib
from approved_scope import authorize

def rows(raw,approvals,repository):
    if len(raw.encode())>262144: raise ValueError('manifest size')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    manifest=json.loads(raw,object_pairs_hook=unique)
    if type(manifest) is not dict or set(manifest)!={'schema','tasks'} or manifest['schema']!=1 or type(manifest['tasks']) is not list: raise ValueError('manifest')
    result=[]
    for item in manifest['tasks']:
        if type(item) is not dict or set(item)!={'task','lane','priority','dependencies'}: continue
        try:
            t=item['task']; id=t['task_id']
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',id) or t['repository']!=repository: continue
            a=approvals[id]
            authorize(t,a)
            if a.get('disclosure') is not True: continue
            digest=hashlib.sha256(json.dumps(item,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            if a.get('manifest_item_sha256')!=digest: continue
            result.append(dict(item,approval=a,repository=repository,files=t['files']))
        except (ValueError,KeyError,TypeError): continue
    return result
