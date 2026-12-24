import json, hashlib, secrets
from pinned_inventory import inventory
from oauth_transport import private_read, private_write

def publish(store,p,row):
    t=row['cp']
    inv=inventory(row['root'],row['commit'],[t['path'],t['test']],[t['path'],t['test']])
    digest=hashlib.sha256(inv[t['path']]).hexdigest()
    arm=p/'scheduled-doc-arm.json'
    current,rev=store.read('pending')
    def payload(nonce):
        return json.dumps({'task_id':t['id'],'nonce':nonce,'objective':t['objective'],'path':t['path'],'before_sha256':digest,'source':inv[t['path']].decode(),'acceptance_tests':inv[t['test']].decode(),'instruction':'Return CP003_PROPOSAL: followed by a JSON array with one object containing path, before_sha256, nonce, replacement (complete module).'})
    if arm.exists():
        a=json.loads(private_read(arm))
        if a['id']!=t['id'] or a['digest']!=digest: raise ValueError('active task conflict')
    elif current.strip():
        existing=json.loads(current)
        nonce=existing.get('nonce')
        if not isinstance(nonce,str) or len(nonce)!=32 or any(c not in '0123456789abcdef' for c in nonce): raise ValueError('invalid pending nonce')
        if current.rstrip('\n')!=payload(nonce): raise ValueError('pending document occupied')
        a={'id':t['id'],'digest':digest,'nonce':nonce}
    else:
        a={'id':t['id'],'digest':digest,'nonce':secrets.token_hex(16)}
    raw=payload(a['nonce'])
    row_hash=hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest()
    payload_hash=hashlib.sha256(raw.encode()).hexdigest()
    if arm.exists() and (a.get('row_sha256')!=row_hash or a.get('payload_sha256')!=payload_hash): raise ValueError('arm scope changed')
    a.update(row_sha256=row_hash,payload_sha256=payload_hash)
    if len(raw.encode())>60000: raise ValueError('task too large')
    if current.strip() and current.rstrip('\n')!=raw: raise ValueError('pending document occupied')
    if not arm.exists(): private_write(arm,json.dumps(a))
    if current.rstrip('\n')==raw: return a
    store.write('pending',rev,[{'insertText':{'location':{'index':1},'text':raw}}])
    if store.pending()!=raw: raise ValueError('publication verification failed')
    return a

def receive(p,row,raw):
    t=row['cp']
    a=json.loads(private_read(p/'scheduled-doc-arm.json'))
    if a['id']!=t['id'] or a.get('row_sha256')!=hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(): raise ValueError('task mismatch')
    prefix='CP003_PROPOSAL:'
    if not raw.startswith(prefix) or len(raw.encode())>65536: raise ValueError('receipt format')
    edits=json.loads(raw[len(prefix):])
    if not isinstance(edits,list) or len(edits)!=1: raise ValueError('one edit')
    e=edits[0]
    if set(e)!={'path','before_sha256','nonce','replacement'} or e['nonce']!=a['nonce'] or e['before_sha256']!=a['digest'] or e['path']!=t['path'] or not isinstance(e['replacement'],str): raise ValueError('receipt identity')
    del e['nonce']
    dest=p/(t['id']+'.proposal.json')
    value=json.dumps(edits,sort_keys=True)
    if dest.exists():
        if json.loads(private_read(dest))!=edits: raise ValueError('receipt conflict')
    else: private_write(dest,value)
    return dest

def connect(p):
    from oauth_transport import service
    from googleapiclient.discovery import build
    from google_docs_adapter import DocsStore
    ids=json.loads(private_read(p/'docs.json'))
    drive=service()
    for i in ids.values():
        m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
        if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
    return DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)

def finalize(store,p,row,result):
    arm=p/'scheduled-doc-arm.json'
    if not arm.exists(): return
    a=json.loads(private_read(arm))
    if a['id']!=row['cp']['id'] or a.get('row_sha256')!=hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(): raise ValueError('arm scope changed')
    if result.get('status') not in ('PASS','FAIL'): raise ValueError('nonterminal result')
    raw=store.pending()
    if raw:
        if hashlib.sha256(raw.encode()).hexdigest()!=a.get('payload_sha256'): raise ValueError('pending payload changed')
        task=json.loads(raw)
        if task['task_id']!=a['id'] or task['nonce']!=a['nonce'] or task['before_sha256']!=a['digest']: raise ValueError('pending identity changed')
    marker='HW_RESULT:'+a['id']+'::'+a['nonce']
    store.ensure_line('log',marker,marker+' '+result['status'])
    if raw: store.clear_if_equal(raw)
    arm.unlink()
