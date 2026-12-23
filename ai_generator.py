"""Narrow generator with durable attempt reservation; injected provider only."""
import json,tempfile
from pathlib import Path
from ledger import Ledger
def generate(task, raw, ledger, provider, *, free_confirmed=False):
    if free_confirmed is not True: raise ValueError('free tier not confirmed')
    if type(raw) is not bytes or len(raw)>100000: raise ValueError('source size')
    doc=json.loads(raw)
    if doc['scripts'].get('test')!='playwright test' or 'test:list' in doc['scripts']: raise ValueError('unsupported source')
    token=ledger.reserve_budget(task)
    if token is None: raise ValueError('budget or duplicate')
    try:
        answer=provider('Return a raw JSON object with exactly one property named test:list. Its value must be the npm command that lists Playwright tests without executing them. Existing test script: playwright test. No wrappers or extra properties.')
        if type(answer) is not str or len(answer)>1024: raise ValueError('response size')
        expected={'test:list':'playwright test --list'}
        def unique(pairs):
            d={}
            for k,v in pairs:
                if k in d: raise ValueError('duplicate key')
                d[k]=v
            return d
        parsed=json.loads(answer,object_pairs_hook=unique)
        if parsed!=expected:
            # Only report bounded structural metadata; never print arbitrary model text.
            value=parsed.get('test:list') if isinstance(parsed,dict) else None
            diagnostic={'object':isinstance(parsed,dict),'key_count':len(parsed) if isinstance(parsed,dict) else None,'expected_key':isinstance(parsed,dict) and 'test:list' in parsed,'value_type':type(value).__name__,'known_variant':value in ('npx playwright test --list','npm exec playwright -- test --list','playwright test --list') if isinstance(value,str) else False}
            raise ValueError('patch policy: '+json.dumps(diagnostic))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'package.json'
            p.write_bytes(raw)
            updated=json.loads(p.read_bytes())
            updated['scripts'].update(expected)
            p.write_text(json.dumps(updated))
            verified=json.loads(p.read_bytes())
            del verified['scripts']['test:list']
            if verified!=doc: raise ValueError('unexpected changes')
        result={'status':'PROPOSED','patch':[{'op':'add','path':'/scripts/test:list','value':expected['test:list']}],'structural_validation':True,'tests_executed':False}
        if not ledger.transition(task,token,'COMPLETE',result): raise RuntimeError('checkpoint')
        return result
    except Exception:
        ledger.transition(task,token,'FAILED',{'reason':'generation or validation failed'})
        raise
