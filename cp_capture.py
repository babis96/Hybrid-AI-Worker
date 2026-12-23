import json,hashlib,time,secrets,sys
from pathlib import Path
from oauth_transport import private_dir,private_read,private_write
from pinned_inventory import inventory
def collect(p,row):
    id=row['cp']['id']
    if (p/(id+'.proposal.json')).exists(): return
    try:
        arm=json.loads(private_read(p/'cp-arm.json'))
        if arm['id']!=id or time.time()>arm['expires']: return
        for f in Path(arm['downloads']).glob('cp003-proposal*.txt'):
            if f.is_symlink() or not f.is_file() or f.stat().st_size>65536 or f.stat().st_mtime<arm['created']: continue
            raw=f.read_text().strip()
            prefix='CP003_PROPOSAL:'
            if not raw.startswith(prefix): continue
            try:
                edits=json.loads(raw[len(prefix):])
                if not isinstance(edits,list) or len(edits)!=1: continue
                e=edits[0]
                if set(e)!={'path','before_sha256','replacement','nonce'} or e['nonce']!=arm['nonce'] or e['path']!=row['cp']['path'] or e['before_sha256']!=arm['digest'] or not isinstance(e['replacement'],str): continue
                del e['nonce']
                private_write(p/(id+'.proposal.json'),json.dumps(edits))
                return
            except (ValueError,TypeError,KeyError): continue
    except (OSError,ValueError,KeyError,TypeError): return
def prepare():
    p=private_dir()
    cfg=json.loads(private_read(p/'service-config.json'))
    c=json.loads(private_read(p/'cp-config.json'))
    t=c['tasks']['scheduled']; path=t['path']; test=t['test']
    inv=inventory(cfg['cp_checkout'],c['commit'],[path,test],[path,test])
    nonce=secrets.token_hex(16); digest=hashlib.sha256(inv[path]).hexdigest()
    if (p/(t['id']+'.proposal.json')).exists(): raise ValueError('proposal already exists')
    private_write(p/'cp-arm.json',json.dumps({'id':t['id'],'nonce':nonce,'digest':digest,'downloads':c['downloads'],'created':time.time(),'expires':time.time()+900}))
    prompt='Schedule a one-time action exactly two minutes from now. Do not solve now. At execution return only CP003_PROPOSAL: followed by a single-line JSON array containing one object with path, before_sha256, nonce, replacement (complete module). Task: '+json.dumps({'objective':t['objective'],'path':path,'before_sha256':digest,'nonce':nonce,'source':inv[path].decode(),'acceptance_tests':inv[test].decode()})
    private_write(p/'cp-scheduled-prompt.txt',prompt)
    print(prompt)
if __name__=='__main__': prepare()
