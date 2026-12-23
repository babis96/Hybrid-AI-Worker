"""One-shot private Drive cycle; no scheduler or paid provider."""
import json, fcntl
from pathlib import Path
from durable_mailbox import deliver
from oauth_transport import private_dir, private_read, service
from ledger import Ledger

def cycle(raw, ledger, send, receive):
    # The caller supplies an immutable pending envelope and fixed private slots.
    send(raw)
    result=deliver(raw,ledger,receive)
    return result

def run(api, raw, source, target, ledger):
    from googleapiclient.http import MediaInMemoryUpload
    if source==target: raise ValueError('distinct slots')
    for i in (source,target):
        m=api.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed,size').execute()
        if m.get('mimeType')!='application/json' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False or int(m.get('size',0))>32768:
            raise ValueError('unsafe slot')
    def write(i,data):
        b=data.encode()
        api.files().update(fileId=i,media_body=MediaInMemoryUpload(b,mimetype='application/json')).execute(num_retries=0)
        if api.files().get_media(fileId=i).execute()!=b: raise RuntimeError('readback mismatch')
    return cycle(raw,ledger,lambda s:write(source,s),lambda s:write(target,s))

def main():
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        raw=private_read(p/'pending.json')
        if len(raw.encode())>16384: raise ValueError('input size')
        result=run(service(),raw,private_read(p/'mailbox.id').strip(),private_read(p/'result.id').strip(),Ledger(p/'ledger.db'))
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__': main()
