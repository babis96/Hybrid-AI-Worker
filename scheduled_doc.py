import json, hashlib, secrets
from pinned_inventory import inventory
from oauth_transport import private_read, private_write

def publish(store,p,row):
    t=row['cp']
    inv=inventory(row['root'],row['commit'],[t['path'],t['test']],[t['path'],t['test']])
    digest=hashlib.sha256(inv[t['path']]).hexdigest()
    arm=p/'scheduled-doc-arm.json'
    if arm.exists():
        a=json.loads(private_read(arm))
        if a['id']!=t['id'] or a['digest']!=digest: raise ValueError('active task conflict')
    else:
        a={'id':t['id'],'digest':digest,'nonce':secrets.token_hex(16)}
        private_write(arm,json.dumps(a))
    raw=json.dumps({'task_id':t['id'],'nonce':a['nonce'],'objective':t['objective'],'path':t['path'],'before_sha256':digest,'source':inv[t['path']].decode(),'acceptance_tests':inv[t['test']].decode(),'instruction':'Return CP003_PROPOSAL: followed by a JSON array with one object containing path, before_sha256, nonce, replacement (complete module).'})
    if len(raw.encode())>60000: raise ValueError('task too large')
    current,rev=store.read('pending')
    if current.rstrip('\n')==raw: return a
    if current.strip(): raise ValueError('pending document occupied')
    store.write('pending',rev,[{'insertText':{'location':{'index':1},'text':raw}}])
    if store.pending()!=raw: raise ValueError('publication verification failed')
    return a
