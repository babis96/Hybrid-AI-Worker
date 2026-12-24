import argparse,os,stat,json
from pathlib import Path
from certified_reuse import collect_certified,backend
from safe_reuse import private_json,provision
from qa_eligibility import digest,write_private_new
from local_reuse_lane import execute_local
from permission_reuse import PATH
ID='PERMISSION-REUSE-001'
def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prepare','approve','execute'])
    p.add_argument('root',type=Path)
    p.add_argument('--confirmation')
    a=p.parse_args()
    root=a.root.resolve(strict=True)
    s=root.stat()
    if a.root.is_symlink() or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700: raise ValueError('private root required')
    d=root/'reuse-approvals'/ID
    if a.action=='prepare':
        r=collect_certified()
        if r['decision']!='REUSE': raise ValueError('not reusable')
        (root/'reuse-approvals').mkdir(mode=0o700)
        d.mkdir(mode=0o700)
        write_private_new(d/'report.json',r)
        print('APPROVE '+digest(r))
    else:
        r=private_json(d/'report.json')
        if a.action=='approve':
            write_private_new(d/'approval.json',provision(r,a.confirmation))
        else:
            row={'lane':'local-reuse','reuse':True,'repository':'babis96/QA-Workstation-','files':[PATH],'task':{'task_id':ID},'evidence_sha256':digest(r)}
            print(json.dumps(execute_local(root,ID,row,backend(root))))
if __name__=='__main__': main()
