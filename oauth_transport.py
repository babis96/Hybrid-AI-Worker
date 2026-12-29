"""One-shot synthetic mailbox transport. OAuth dependencies loaded only on demand."""
import os,json,stat
from pathlib import Path
from ledger import Ledger
from bridge import ingest
SCOPE='https://www.googleapis.com/auth/drive.file'
def private_dir():
    p=Path.home()/'.config'/'hybrid-worker'
    p.mkdir(mode=0o700,parents=True,exist_ok=True)
    if p.is_symlink() or p.stat().st_uid!=getattr(os,"getuid",lambda:None)() or stat.S_IMODE(p.stat().st_mode)!=0o700:
        raise ValueError('unsafe config directory')
    return p
def private_read(p):
    fd=os.open(p,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0))
    with os.fdopen(fd,'r') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=getattr(os,"getuid",lambda:None)() or s.st_mode&0o077:
            raise ValueError('unsafe credential file')
        return f.read(65537)
def private_write(p,value):
    import tempfile
    fd,name=tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f:
            f.write(value); f.flush(); os.fsync(f.fileno())
        os.replace(name,p)
    finally:
        if os.path.exists(name): os.unlink(name)
def service():
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    p=private_dir(); token=p/'token.json'
    if token.exists():
        c=Credentials.from_authorized_user_info(json.loads(private_read(token)),[SCOPE])
        if not c.valid:
            c.refresh(Request())
    else:
        flow=InstalledAppFlow.from_client_config(json.loads(private_read(p/'client.json')),[SCOPE])
        c=flow.run_local_server(host='127.0.0.1',port=0,open_browser=False)
    if set(c.granted_scopes or c.scopes or [])!={SCOPE}: raise ValueError('unexpected scopes')
    private_write(token,c.to_json())
    return build('drive','v3',credentials=c,cache_discovery=False)
def process(raw,ledger):
    e=json.loads(raw)
    if e.get('scope')!='synthetic': raise ValueError('synthetic only')
    return ingest(raw,ledger=ledger)

def mailbox_create(api):
    return api.files().create(body={'name':'Hybrid Worker synthetic mailbox','mimeType':'application/json'},fields='id').execute()['id']

def mailbox_once(api,file_id,ledger):
    from googleapiclient.http import MediaInMemoryUpload
    meta=api.files().get(fileId=file_id,fields='id,mimeType,size,ownedByMe,shared,trashed').execute()
    if meta.get('mimeType')!='application/json' or not meta.get('ownedByMe') or meta.get('shared') or meta.get('trashed') or int(meta.get('size',0))>16384:
        raise ValueError('unsafe mailbox')
    raw=api.files().get_media(fileId=file_id).execute()
    if len(raw)>16384: raise ValueError('mailbox too large')
    result=process(raw.decode('utf-8'),ledger)
    # Separate result file: never overwrite the incoming task.
    return api.files().create(body={'name':'Hybrid Worker synthetic result','mimeType':'application/json'},media_body=MediaInMemoryUpload(result.encode(),mimetype='application/json'),fields='id').execute()['id']
