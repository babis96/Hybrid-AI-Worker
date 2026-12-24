import json,hashlib,subprocess,tempfile,fcntl
from pathlib import Path
from oauth_transport import private_dir,private_read,service
from google_docs_adapter import DocsStore
from discovery_audit import audit
from discovery_repair import validate_config,listing
from targeted_patch import discovery_patch
from discovery_fixture import fixture,inventory_gate
from generic_generator import generate
from generic_gemini import generate as remote
from repair_cycle import repair
from ledger import Ledger
def main():
    from googleapiclient.discovery import build
    p=private_dir()
    with open(p/'cycle.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        cfg=json.loads(private_read(p/'approval-local.json'))
        ids=json.loads(private_read(p/'docs.json')); drive=service()
        for i in ids.values():
            m=drive.files().get(fileId=i,fields='mimeType,ownedByMe,shared,trashed').execute()
            if m.get('mimeType')!='application/vnd.google-apps.document' or m.get('ownedByMe') is not True or m.get('shared') is not False or m.get('trashed') is not False: raise ValueError('unsafe document')
        store=DocsStore(build('docs','v1',credentials=drive._http.credentials,cache_discovery=False),ids)
        raw=store.pending()
        if not raw: print('IDLE'); return
        e=json.loads(raw)
        if set(e)!={'scope','repository','branch','commit','task'} or e['scope']!='discovery-repair' or e['repository']!=cfg['repository'] or e['branch']!=cfg['branch'] or e['branch'] in ('main','master'): raise ValueError('scope')
        t=e['task']; root=Path(cfg['checkout']).resolve()
        def git(*args): return subprocess.check_output(['git','-C',str(root),'-c','core.hooksPath=/dev/null',*args],timeout=30)
        if git('rev-parse','HEAD').decode().strip()!=e['commit'] or git('rev-parse','refs/heads/'+e['branch']).decode().strip()!=e['commit']: raise ValueError('stale checkout')
        a=audit(root); expected={Path(x['path']).name for x in a['files'] if x['playwright'] and x['default_discovery']}; nodes=set(a['suspected_conflicts'])
        if len(expected)!=21 or len(nodes)!=65: raise ValueError('inventory changed')
        path='playwright.config.ts'; source=git('show',e['commit']+':'+path)
        inv={path:source}; policy={'files':{path},'suites':{'discovery'}}
        if t['files']!=[path] or t['suite']!='discovery': raise ValueError('task scope')
        offline=e['task']['objective'].startswith('OFFLINE:')
        if not offline and input('Confirm billing disabled and approve sending ONLY Playwright configuration to Gemini (type NO BILLING): ')!='NO BILLING': raise ValueError('not approved')
        key='' if offline else private_read(p/'gemini.key'); ledger=Ledger(p/'ledger.db'); attempt=0
        def propose(task,feedback):
            nonlocal attempt
            attempt+=1
            if offline:
                return [{'path':path,'before_sha256':hashlib.sha256(source).hexdigest(),'replacement':discovery_patch(source.decode(),"  testDir: 'tests',\n  testMatch: '**/*.spec.ts',")}]
            reservation = []
            def reserve(_):
                identity={'task_id':task['task_id'],'nonce':task['nonce']+'-AI-'+str(attempt),'revision':task['revision'],'allowed_keys':[hashlib.sha256(raw.encode()).hexdigest()]}
                token = ledger.reserve_budget(identity,ai=True)
                if token is not None: reservation.append((identity,token))
                return token is not None
            try:
                result = generate(task,inv,policy,lambda payload:remote(payload,key,free_confirmed=True,feedback=feedback),reserve,approved_disclosure=True)
            except BaseException:
                for identity,token in reservation:
                    ledger.transition(identity,token,'FAILED',{'phase':'proposal','reason':'generation interrupted or failed'})
                raise
            for identity,token in reservation:
                if not ledger.transition(identity,token,'COMPLETE',{'phase':'proposal','qa_certified':False}):
                    raise RuntimeError('reservation lost')
            return result
        def run(task,patch):
            try:
                replacement=patch[0]['replacement']
                if replacement.startswith("  testDir: 'tests',"):
                    replacement=discovery_patch(source.decode(),replacement)
                validate_config(source.decode(),replacement)
            except ValueError: return {'status':'FAIL','executed':0,'exit_code':2}
            with tempfile.TemporaryDirectory() as d:
                w=Path(d)/'work'
                git('worktree','add','--detach',str(w),e['commit'])
                try:
                    (w/path).write_text(replacement)
                    base=listing(w,cfg['dependencies'],expected)
                    full=listing(w,cfg['dependencies'],expected,fixture=fixture())
                    ok=inventory_gate(base,full,expected)
                    print(json.dumps({'base':base,'full':full,'missing_full':sorted(expected-set(full['listed_names'])),'inventory_pass':ok},sort_keys=True),flush=True)
                    return {'status':'PASS' if ok else 'FAIL','executed':full['listed_tests'],'exit_code':0 if ok else 1}
                finally: git('worktree','remove','--force',str(w))
        result=repair(t,inv,policy,propose,run,p/'ledger.db',approved=True,max_attempts=2)
        result.update(project_tests_executed=False,node_tests_executed=False,node_files_preserved=len(nodes),expected_playwright_files=len(expected))
        marker='HW_RESULT:'+t['task_id']+'::'+t['nonce']
        store.ensure_line('inbox',marker,marker+' '+json.dumps(result,sort_keys=True))
        store.ensure_line('log',marker,marker+' '+result['status'])
        store.clear_if_equal(raw)
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__': main()
