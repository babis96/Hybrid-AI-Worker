"""Recoverable one-shot synthetic mailbox, with pre-provisioned output file."""
import json, hashlib, sqlite3, fcntl
from contextlib import closing
from bridge import ingest
from contracts import validate_task

def deliver(raw, ledger, publish):
    if type(raw) is not str or len(raw.encode())>16384: raise ValueError('input size')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    e=json.loads(raw,object_pairs_hook=unique)
    if type(e) is not dict or set(e)!={'scope','task','document','patch'} or e['scope']!='synthetic':
        raise ValueError('scope')
    t=e['task']; validate_task(t)
    digest=hashlib.sha256(json.dumps(e,sort_keys=True,allow_nan=False).encode()).hexdigest()
    key=(t['task_id'],t['nonce'])
    with open(str(ledger.path)+'.delivery.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with closing(ledger.connect()) as c:
            c.execute('CREATE TABLE IF NOT EXISTS delivery (id TEXT, nonce TEXT, digest TEXT, PRIMARY KEY(id,nonce))')
            row=c.execute('SELECT digest FROM delivery WHERE id=? AND nonce=?',key).fetchone()
            if row and row[0]!=digest: raise ValueError('payload conflict')
            if not row:
                if ledger.read(t) is not None: raise ValueError('legacy identity')
                c.execute('INSERT INTO delivery VALUES (?,?,?)',(*key,digest))
        saved=ledger.read(t)
        if saved is None:
            result=json.loads(ingest(raw,ledger=ledger))
            if result['outcome']['status']=='BLOCKED': return result
        else:
            state,outcome=saved
            if state not in ('COMPLETE','FAILED') or outcome is None:
                raise RuntimeError('interrupted execution; manual review required')
            result={'task_id':key[0],'nonce':key[1],'revision':t['revision'],'outcome':outcome}
        publish(json.dumps(result,sort_keys=True,allow_nan=False))
        return result

def once(api, source, target, ledger):
    from googleapiclient.http import MediaInMemoryUpload
    if source==target: raise ValueError('distinct mailboxes required')
    for i in (source,target):
        m=api.files().get(fileId=i,fields='mimeType,size,ownedByMe,shared,trashed').execute()
        if m.get('mimeType')!='application/json' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False or int(m.get('size',0))>32768:
            raise ValueError('unsafe mailbox')
    raw=api.files().get_media(fileId=source).execute()
    def publish(payload):
        data=payload.encode()
        api.files().update(fileId=target,media_body=MediaInMemoryUpload(data,mimetype='application/json')).execute()
        if api.files().get_media(fileId=target).execute()!=data: raise RuntimeError('delivery verification failed')
    return deliver(raw.decode('utf-8'),ledger,publish)

if __name__=='__main__':
    from oauth_transport import service,private_dir,private_read
    from ledger import Ledger
    p=private_dir()
    result=once(service(),private_read(p/'mailbox.id').strip(),private_read(p/'result.id').strip(),Ledger(p/'ledger.db'))
    print(json.dumps(result,sort_keys=True))
