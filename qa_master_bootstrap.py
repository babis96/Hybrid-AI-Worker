import argparse,json
from pathlib import Path
from qa_live_review import PIN,REPO
from qa_inventory import collect,verify
from qa_eligibility import digest,write_private_new
from qa_master_import import candidates
from oauth_transport import private_read
import subprocess

def catalog():
    raw=subprocess.check_output(['gh','api','--method','GET','-H','Accept: application/vnd.github.raw+json',f'repos/{REPO}/contents/PRODUCT_MASTER_BACKLOG.md?ref={PIN}'],timeout=30)
    if len(raw)>262144: raise ValueError('catalog size')
    return candidates(raw.decode('utf-8-sig'))

def plan(c):
    task=c['QBE-001']
    if task['dependencies'] or task['status']!='UNVERIFIED': raise ValueError('unexpected root')
    return {'repository':REPO,'pin':PIN,'task':task,'scope':'QBE-001-A-inventory-subset','disclosure':False,'delivery':False}

def approve(directory,proposal,confirmation):
    if confirmation!='APPROVE '+digest(proposal): raise ValueError('approval required')
    write_private_new(directory/'approval.json',proposal)

def execute(directory,proposal,collector=collect):
    if json.loads(private_read(directory/'approval.json'))!=proposal: raise ValueError('approval mismatch')
    report=collector()
    certificate=verify(report,collector())
    write_private_new(directory/'inventory.json',report)
    write_private_new(directory/'certificate.json',certificate)
    return certificate

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--approve')
    args=parser.parse_args()
    c=catalog(); proposal=plan(c)
    if not args.approve:
        print(json.dumps({'tasks':len(c),'proposal':proposal,'confirmation':'APPROVE '+digest(proposal)}))
        return
    approve(args.directory,proposal,args.approve)
    print(json.dumps(execute(args.directory,proposal)))
if __name__=='__main__': main()
