import json,tempfile
from pathlib import Path
from generic_cli import fixture
from generic_generator import generate
from generic_executor import execute
from repair_cycle import repair
def main():
    inv,policy,e=fixture()
    calls=[]; evidence=[]
    def propose(task,feedback):
        def provider(payload):
            calls.append(feedback)
            patch=[dict(x) for x in e['patch']]
            if feedback is None: patch[0]['replacement']='x=3'
            return json.dumps(patch)
        return generate(task,inv,policy,provider,lambda _:True,approved_disclosure=True)
    def run(task,patch):
        r=execute(task,inv,policy,patch,approved=True)
        evidence.append(r)
        return r
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/'db'
        result=repair(e['task'],inv,policy,propose,run,db,approved=True)
        replay=repair(e['task'],inv,policy,propose,run,db,approved=True)
        if result!=replay or len(calls)!=2 or [r['status'] for r in evidence]!=['FAIL','PASS']: raise RuntimeError('repair probe failed')
        print(json.dumps({'status':'PASS','attempts':evidence,'replay_verified':True,'provider':'deterministic-offline'},sort_keys=True))
if __name__=='__main__': main()
