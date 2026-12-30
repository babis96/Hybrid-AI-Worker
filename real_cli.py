import json,hashlib,fcntl,tempfile,subprocess
from pathlib import Path
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from approved_scope import authorize
from pinned_inventory import inventory
from dispatcher import dispatch
from dispatch_checkpoint import deliver
from discovery_repair import listing,validate_config
from discovery_fixture import fixture,inventory_gate
from real_dispatch import execute as repair
from node_acceptance import run as acceptance
from acceptance_budget import CHECKS
from generic_gemini import measured_generate
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe doc')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=store.pending()
        if not raw: print('IDLE'); return
        task=json.loads(raw)
        cfg=json.loads(private_read(p/'approval-local.json'))
        approval=json.loads(private_read(p/'real-approval.json'))
        authorize(task,approval)
        if any(task[k]!=cfg[k] for k in ('repository','branch')): raise ValueError('pilot scope')
        root=Path(cfg['checkout']).resolve()
        inv=inventory(root,task['commit'],task['files'],approval['files'])
        if task['suite']=='node-budget':
            if task['files']!=approval['files'] or len(inv)!=1 or approval.get('disclosure') is not True: raise ValueError('scope')
            def execute_ai(t):
                baseline=acceptance(inv,CHECKS)
                if baseline['status']!='FAIL' or baseline['exit_code']!=1: raise ValueError('baseline not reproduced')
                print('BASELINE FAIL',flush=True)
                if input('Confirm free-tier project, billing disabled and source disclosure permitted (type NO BILLING): ')!='NO BILLING': raise ValueError('not confirmed')
                key=private_read(p/'gemini.key').strip()
                result=repair(t,approval,root,p/'ledger.db',lambda payload,history:measured_generate(payload,key,usage_db=p/'ledger.db',usage_task=t['task_id'],free_confirmed=True,feedback=history,anchored=True),lambda staged:acceptance(staged,CHECKS),True)
                return dict(result,baseline=baseline)
            result=deliver(store,p/'ledger.db',task,execute_ai)
            store.clear_if_equal(raw)
            print(json.dumps(result,sort_keys=True))
            if result['status']!='PASS': raise SystemExit(1)
            return
        if task['suite']!='discovery' or task['files']!=['playwright.config.ts']: raise ValueError('pilot scope')
        name=task['files'][0]; before=inv[name].decode()
        old="testDir: 'tests',"; new=old+"\n  testMatch: '**/*.spec.ts',"
        edit={'path':name,'before_sha256':hashlib.sha256(inv[name]).hexdigest(),'old':old,'new':new}
        def runner(staged):
            validate_config(before,staged[name].decode())
            with tempfile.TemporaryDirectory() as d:
                w=Path(d)/'work'
                subprocess.run(['git','-C',str(root),'-c','core.hooksPath=/dev/null','worktree','add','--detach',str(w),task['commit']],check=True,timeout=60)
                try:
                    (w/name).write_bytes(staged[name])
                    expected={x.name for x in (w/'tests').rglob('*.spec.ts')}
                    base=listing(w,cfg['dependencies'],expected)
                    full=listing(w,cfg['dependencies'],expected,fixture=fixture())
                    return {'status':'PASS' if inventory_gate(base,full,expected) else 'FAIL','base':base,'full':full,'browser_tests_executed':False}
                finally:
                    subprocess.run(['git','-C',str(root),'worktree','remove','--force',str(w)],check=True,timeout=60)
        def execute(t):
            env={k:t[k] for k in ('task_id','nonce','revision','suite')}; env['edits']=[edit]
            return dispatch(env,inv,{'discovery':{name}},{'discovery':runner})
        result=deliver(store,p/'ledger.db',task,execute)
        store.clear_if_equal(raw)
        print(json.dumps(result,sort_keys=True))
        if result['status']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
