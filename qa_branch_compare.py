import itertools,re,json
from qa_inventory import get
from qa_live_review import REPO
from qa_eligibility import digest,write_private_new

def tree(pin,reader=get):
    if not re.fullmatch('[0-9a-f]{40}',pin): raise ValueError('pin')
    commit=reader(f'repos/{REPO}/git/commits/{pin}')
    if commit['sha']!=pin: raise ValueError('commit mismatch')
    sha=commit['tree']['sha']
    obj=reader(f'repos/{REPO}/git/trees/{sha}?recursive=1')
    if obj['sha']!=sha or obj.get('truncated') is not False: raise ValueError('incomplete tree')
    result={}
    for entry in obj['tree']:
        if entry['type']!='blob': continue
        path=entry['path']
        if path in result or not re.fullmatch('[0-9a-f]{40}',entry['sha']): raise ValueError('tree entry')
        result[path]=entry['sha']
    if not result: raise ValueError('empty tree')
    return result

def compare(pins,reader=get):
    if set(pins)!={'integration','competitive','business','continuous'}: raise ValueError('scope')
    trees={k:tree(v,reader) for k,v in sorted(pins.items())}
    pairs={}
    for a,b in itertools.combinations(trees,2):
        x,y=trees[a],trees[b]; common=x.keys()&y.keys()
        pairs[a+':'+b]={'same':sorted(p for p in common if x[p]==y[p]),'changed':sorted(p for p in common if x[p]!=y[p]),'left_only':sorted(x.keys()-y.keys()),'right_only':sorted(y.keys()-x.keys())}
    return {'pins':pins,'pairs':pairs,'parent_certified':False}

def verify(report,pins,reader=get):
    if report!=compare(pins,reader): raise ValueError('evidence mismatch')
    return {'scope':'QBE-001-B-tree-comparison','status':'PASS','evidence_sha256':digest(report),'parent_certified':False}

def envelopes(report,certificate):
    if certificate.get('scope')!='QBE-001-B-tree-comparison' or certificate.get('status')!='PASS' or certificate.get('evidence_sha256')!=digest(report): raise ValueError('certificate')
    return [{'id':'QBE-001-C','kind':'manual-review','evidence_sha256':digest(report),'approved':False,'executable':False,'objective':'Review divergent interfaces and semantic overlap before parent certification'}]

def main():
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path)
    for k in ('integration','competitive','business','continuous'): p.add_argument(k)
    a=p.parse_args()
    pins={k:getattr(a,k) for k in ('integration','competitive','business','continuous')}
    report=compare(pins)
    certificate=verify(report,pins)
    write_private_new(a.directory/'comparison.json',report)
    write_private_new(a.directory/'review.json',{'certificate':certificate,'envelopes':envelopes(report,certificate)})
    print(json.dumps({'pairs':{k:{n:len(v) for n,v in row.items()} for k,row in report['pairs'].items()},'certificate':certificate},indent=2))
if __name__=='__main__': main()
