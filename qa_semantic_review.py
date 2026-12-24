import base64,hashlib,json,re,subprocess,tempfile
from pathlib import Path
from qa_inventory import get
from qa_live_review import REPO
from qa_eligibility import digest,write_private_new

def source(pin,path,reader=get):
    if not re.fullmatch('[0-9a-f]{40}',pin): raise ValueError('pin')
    obj=reader(f'repos/{REPO}/contents/{path}?ref={pin}')
    raw=base64.b64decode(obj['content'])
    if len(raw)>262144 or hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=obj['sha']: raise ValueError('blob')
    return raw,obj['sha']

def inspect(raw):
    text=raw.decode('utf-8-sig')
    return sorted(set(re.findall(r'(?:export\\s+)?function\\s+(\\w+)\\s*\\(',text)))

def review(pins,paths,reader=get):
    if set(pins)!={'integration','competitive','business','continuous'}: raise ValueError('scope')
    result={}
    for path in paths:
        if not re.fullmatch(r'[A-Za-z0-9_./-]+\\.(?:mjs|cjs|js)',path) or '..' in path.split('/'): raise ValueError('path')
        versions={}
        for name,pin in sorted(pins.items()):
            raw,sha=source(pin,path,reader)
            versions[name]={'blob':sha,'interfaces':inspect(raw)}
        identical=len({v['blob'] for v in versions.values()})==1
        result[path]={'versions':versions,'classification':'identical_bytes' if identical else 'review_required'}
    return {'pins':pins,'modules':result,'parent_certified':False}

def verify(report,pins,paths,reader=get):
    if report!=review(pins,paths,reader): raise ValueError('evidence mismatch')
    return {'status':'PASS','scope':'interface-inventory-only','evidence_sha256':digest(report)}

def proposals(report,certificate):
    if certificate!= {'status':'PASS','scope':'interface-inventory-only','evidence_sha256':digest(report)}: raise ValueError('certificate')
    return [{'id':'REUSE-'+str(i+1),'path':p,'kind':'contract-review','evidence_sha256':digest(report),'approved':False,'executable':False} for i,(p,v) in enumerate(sorted(report['modules'].items())) if v['classification']=='review_required']

def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path)
    p.add_argument('comparison',type=Path)
    p.add_argument('paths',nargs='+')
    a=p.parse_args()
    pins=json.loads(a.comparison.read_text())['pins']
    r=review(pins,a.paths)
    c=verify(r,pins,a.paths)
    write_private_new(a.directory/'semantic-review.json',{'report':r,'certificate':c,'proposals':proposals(r,c)})
    print(json.dumps({'modules':len(r['modules']),'identical':sum(v['classification']=='identical_bytes' for v in r['modules'].values()),'review_required':len(proposals(r,c)),'certificate':c},indent=2))
if __name__=='__main__': main()
