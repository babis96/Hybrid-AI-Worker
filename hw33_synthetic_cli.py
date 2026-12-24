import json,tempfile
from pathlib import Path
from approved_inbox import receive
from synthetic_registry import registry,execute
def main():
    with tempfile.TemporaryDirectory() as d:
        reg=registry()
        for a in reg.values():
            p={k:a[k] for k in ('task_id','nonce','revision','source_sha256')}
            p['replacement']=a['source'].replace(' > ',' >= ')
            r=receive(json.dumps(p),reg,Path(d,'receipts.db'),execute)
            print(json.dumps(r,sort_keys=True))
            if r['status']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
