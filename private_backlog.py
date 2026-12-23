import json,hashlib
from pinned_inventory import inventory
from node_acceptance import run
from acceptance_budget import CHECKS
from adversarial_budget import ADVERSARIAL
def registry(root,approval):
    def prepare(x):
        if x!=approval['input']: raise ValueError('unapproved input')
        inv=inventory(root,x['commit'],x['files'],approval['input']['files'])
        name=x['files'][0]
        if len(inv)!=1 or hashlib.sha256(inv[name]).hexdigest()!=approval['sha256']: raise ValueError('source mismatch')
        old=approval['old'].encode(); new=approval['new'].encode()
        if not old or inv[name].count(old)!=1: raise ValueError('anchor')
        return {name:inv[name].replace(old,new,1)}
    return {'private-node':(prepare,lambda s:run(s,CHECKS,3),lambda s:run(s,ADVERSARIAL,6))}
def ingest_batch(backlog,store,approved):
    raw=store.pending()
    if not raw: return
    if len(raw.encode())>65536: raise ValueError('size')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('duplicate key')
            d[k]=v
        return d
    batch=json.loads(raw,object_pairs_hook=unique)
    if batch!=approved: raise ValueError('unapproved batch')
    for t in batch['tasks']:
        backlog.add(t['id'],{'suite':t['suite'],'input':t['input']},t['priority'],t['deps'])
    store.clear_if_equal(raw)
