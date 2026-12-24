import json
from scheduled_doc import receive
def collect(store,p,row,arm):
    raw,_=store.read('inbox')
    if len(raw.encode())>262144: raise ValueError('inbox too large')
    matches=[]
    for line in raw.splitlines():
        if not line.startswith('CP003_PROPOSAL:'): continue
        try:
            edits=json.loads(line[len('CP003_PROPOSAL:'):])
            if type(edits) is list and len(edits)==1 and type(edits[0]) is dict and edits[0].get('nonce')==arm['nonce']:
                matches.append(line)
        except ValueError: continue
    if len(set(matches))>1: raise ValueError('conflicting proposals')
    if matches: return receive(p,row,matches[0])
    return None

def archive_pending(store,expected_sha256):
    import hashlib
    raw=store.pending()
    if not raw: return False
    digest=hashlib.sha256(raw.encode()).hexdigest()
    if digest!=expected_sha256: raise ValueError('pending changed')
    task=json.loads(raw)
    if task.get('task_id')!='CP003-01': raise ValueError('unexpected legacy task')
    marker='HW_ARCHIVE:'+digest
    store.ensure_line('log',marker,marker+' '+json.dumps(raw,ensure_ascii=True))
    store.clear_if_equal(raw)
    return True
