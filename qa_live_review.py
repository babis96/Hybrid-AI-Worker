import subprocess,json,hashlib,os,tempfile
from pathlib import Path
from qa_master_import import candidates

PIN='19fe26d0c66fefc0bb00a7d5e33f833898a56b74'
REPO='babis96/QA-Workstation-'
BLOB='ae90dee9d98a770d35918afc9b24fd569daaaf6c'

def review():
    raw=subprocess.check_output(['gh','api','--method','GET',f'repos/{REPO}/contents/PRODUCT_MASTER_BACKLOG.md?ref={PIN}','-H','Accept: application/vnd.github.raw+json'],timeout=30)
    if len(raw)>262144: raise ValueError('size')
    if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=BLOB: raise ValueError('blob mismatch')
    catalog=candidates(raw.decode('utf-8'))
    if len(catalog)!=200: raise ValueError('catalog count')
    first=catalog['QBE-001']
    if first['dependencies'] or first['status']!='UNVERIFIED': raise ValueError('first task')
    return dict(commit=PIN,count=len(catalog),first_candidate=first,approved=False)

if __name__=='__main__':
    print(json.dumps(review(),ensure_ascii=False,indent=2))
