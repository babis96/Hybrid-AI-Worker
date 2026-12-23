import json,hashlib,tempfile,subprocess,fcntl
from pathlib import Path
from oauth_transport import private_dir,private_read
from parallel_backlog import ParallelBacklog
from parallel_api import run_api
from generic_gemini import generate
from discovery_repair import listing,validate_config
from discovery_fixture import fixture,inventory_gate
from pinned_inventory import inventory
BASE='a93e10f9fb6cc7de15c367dc1a19120f0a1d40fa'
NAME='playwright.config.ts'
def main():
    p=private_dir()
    with open(p/'hw37.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cfg=json.loads(private_read(p/'approval-local.json'))
        if cfg['repository']!='babis96/QA-Workstation-': raise ValueError('repository')
        root=Path(cfg['checkout']).resolve()
        source=inventory(root,BASE,[NAME],[NAME])[NAME].decode()
        t=dict(task_id='HW37-2',nonce='API037',revision=1,repository=cfg['repository'],branch='implementation/hw037-api-pilot',commit=BASE,files=[NAME],suite='discovery',objective="Restrict Playwright test discovery to *.spec.ts using a single testMatch property immediately after testDir. Preserve all other configuration.")
        a=dict(t,disclosure=True,task_sha256=hashlib.sha256(json.dumps(t,sort_keys=True,separators=(',',':')).encode()).hexdigest())
        if input('Confirm current Gemini project free tier, billing disabled and private source disclosure permitted (NO BILLING): ')!='NO BILLING': raise ValueError('not confirmed')
        key=private_read(p/'gemini.key').strip()
        q=ParallelBacklog(p/'parallel.db')
        # Recover only the known pre-provider budget rejection.
        from contextlib import closing
        import sqlite3
        with closing(sqlite3.connect(p/'ledger.db')) as ledger:
            if ledger.execute("SELECT 1 FROM ai22 WHERE identity LIKE 'HW37-1::%'").fetchone(): raise ValueError('previous API reservation requires review')
        with closing(q.connect()) as c:
            c.execute("UPDATE backlog SET state='CANCELLED',token=NULL WHERE id='HW37-1' AND state='INTERRUPTED'")
        q.add_task(t['task_id'],dict(lane='free-api',repository=t['repository'],files=t['files'],task=t,approval=a))
        def runner(staged):
            validate_config(source,staged[NAME].decode())
            with tempfile.TemporaryDirectory() as d:
                w=Path(d)/'work'
                cmd=['git','-C',str(root),'-c','core.hooksPath=/dev/null','worktree']
                subprocess.run(cmd+['add','--detach',str(w),BASE],check=True,timeout=60)
                try:
                    expected={x.name for x in (w/'tests').rglob('*.spec.ts')}
                    baseline=listing(w,cfg['dependencies'],expected)
                    if baseline['status']!='FAIL': raise ValueError('baseline not reproduced')
                    (w/NAME).write_bytes(staged[NAME])
                    base=listing(w,cfg['dependencies'],expected)
                    full=listing(w,cfg['dependencies'],expected,fixture=fixture())
                    return dict(status='PASS' if inventory_gate(base,full,expected) else 'FAIL',exit_code=0 if inventory_gate(base,full,expected) else 1,baseline=baseline,base=base,full=full,browser_tests_executed=False)
                finally:
                    subprocess.run(cmd+['remove','--force',str(w)],check=True,timeout=60)
        result=run_api(q,root,p/'ledger.db',lambda payload,history:generate(payload,key,free_confirmed=True,feedback=history,anchored=True),runner,True,daily_limit=450)
        print(json.dumps(result,sort_keys=True))
        if not result or result['status']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
