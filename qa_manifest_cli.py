import argparse,json,os
from pathlib import Path
from oauth_transport import private_read
from qa_master_import import manifest
from project_sync import read_pinned

def main():
    p=argparse.ArgumentParser()
    p.add_argument('commit'); p.add_argument('items',type=Path); p.add_argument('approvals',type=Path); p.add_argument('output',type=Path)
    p.add_argument('--credential',type=Path)
    a=p.parse_args()
    raw=read_pinned('babis96/QA-Workstation-',a.commit,'PRODUCT_MASTER_BACKLOG.md',a.credential)
    result=manifest(raw,json.loads(private_read(a.items)),json.loads(private_read(a.approvals)))
    if a.output.name!='WORKER_TASKS.json': raise ValueError('output name')
    with os.fdopen(os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'w') as f:
        json.dump(result,f,sort_keys=True,indent=2)
        f.write('\n')
if __name__=='__main__': main()
