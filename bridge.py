"""Offline synthetic bridge; never connects to Drive or private repositories."""
import json
from runner import execute

def ingest(raw, *, ledger):
    if type(raw) is not str or len(raw.encode())>16384:
        raise ValueError('invalid envelope size')
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result: raise ValueError('duplicate key')
            result[k]=v
        return result
    envelope=json.loads(raw,object_pairs_hook=unique)
    if type(envelope) is not dict or set(envelope)!= {'task','document','patch','scope'} or envelope['scope']!='synthetic':
        raise ValueError('invalid scope or envelope')
    task=envelope['task']
    outcome=execute(task,envelope['document'],envelope['patch'],ledger=ledger)
    return json.dumps({'task_id':task['task_id'],'nonce':task['nonce'],'revision':task['revision'],'outcome':outcome},sort_keys=True)
