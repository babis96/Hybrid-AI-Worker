import traceback, sys
from shared_budget import MAX_DAILY_CALLS

def current_quota_used(db):
    import sqlite3
    from contextlib import closing
    if not db.exists():
        return 0
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro', uri=True, timeout=5)) as c:
        c.execute('BEGIN')
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        legacy = c.execute("SELECT COALESCE(SUM(used),0) FROM budget WHERE day=date('now')").fetchone()[0] if 'budget' in tables else 0
        anchored = c.execute("SELECT COUNT(*) FROM ai22 WHERE day=date('now')").fetchone()[0] if 'ai22' in tables else 0
        if legacy < 0: raise ValueError('invalid quota ledger')
        return legacy + anchored

from reliability_checkpoints import write_checkpoint, record_worker_heartbeat, check_heartbeat_health
import json,signal,threading,hashlib
from pathlib import Path
from oauth_transport import private_dir,private_read,private_write
from parallel_backlog import ParallelBacklog
from backlog_feeder import feed_approved
from master_backlog_bridge import rows as master_rows
from orchestrator import Orchestrator
from approved_scope import authorize
from real_dispatch import execute
from generic_gemini import generate
from pinned_inventory import inventory
from dispatcher import dispatch
from node_acceptance import run as acceptance
from acceptance_budget import CHECKS
from adversarial_budget import ADVERSARIAL
from quality_gate import evaluate

def emit_service_heartbeat(cfg_dir, service_state="active", quota_used=0, daily_limit=48, seq=None):
    import json, sqlite3
    ws_path = cfg_dir / "WORKER_STATUS.json"
    prev_seq = 0
    if ws_path.exists():
        try:
            prev_seq = int((json.loads(ws_path.read_text(encoding="utf-8")).get("latest") or {}).get("seq", 0))
        except Exception:
            prev_seq = 0
    next_seq = seq if seq is not None else (prev_seq + 1)
    health = check_heartbeat_health(cfg_dir)
    if health.get("stale"):
        write_checkpoint(cfg_dir, "WORKER-HEARTBEAT", "heartbeat_check", "FAIL", {"reason": f"stale_heartbeat_{health.get('age_sec')}s"})
    return record_worker_heartbeat(cfg_dir, next_seq, service_state, int(quota_used), int(daily_limit))


def persist_service_result(p,q,id,row,result):
    from contextlib import closing
    with closing(q.connect()) as c:
        token=c.execute("SELECT token FROM backlog WHERE id=? AND state='RUNNING'",(id,)).fetchone()
    if not token: raise ValueError('missing reservation')
    envelope={'token':token[0],'task_digest':hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(),'result':result}
    private_write(p/(id+'.service-result.json'),json.dumps(envelope))

def execute_api_task(p,cfg,id,row,task,approval,root,gate,persist):
    from host_regression import expected_checks, PATH
    authorize(task,approval)
    suite=task['suite']
    files=task['files']
    python_scope=suite=='python-failure-class' and files==['real_dispatch.py']
    if not python_scope and (not expected_checks(suite) or len(files)!=1 or not files[0].endswith('.mjs')):
        raise ValueError('independent oracle scope unavailable')
    paths={'node-permission':PATH,'node-privacy':'dashboard/privacy-guard.mjs','node-pricing':'lib/onboarding/pricing-rules.mjs'}
    if suite in paths and files!=[paths[suite]]:
        raise ValueError('independent oracle path mismatch')
    baseline=inventory(root,task['commit'],files,approval['files'])
    write_checkpoint(p,id,'api_request','STARTED',{'suite':task['suite']})
    key=private_read(p/'gemini.key').strip()
    raw_limit=cfg.get('daily_limit',2)
    daily_limit=raw_limit if type(raw_limit) is int and 1<=raw_limit<=450 else 2
    from host_regression import regression, expected_checks
    checks=expected_checks(suite)
    if python_scope:
        from restricted_python_runner import evaluate as python_evaluate,cases
        from live_attempt_gate import digest
        gate=lambda staged:python_evaluate(staged,baseline)
        checks=tuple(str(i) for i in range(1,len(cases())+1))
        def regression(task,approval,inv,edits):
            envelope={k:task[k] for k in ('task_id','nonce','revision','suite')}
            envelope['edits']=edits
            result=dispatch(envelope,inv,{suite:set(files)},{suite:gate})
            return dict(result['result'],candidate_sha256=digest(edits))
    try:
        result=execute(task,approval,root,p/'ledger.db',lambda payload,history:generate(payload,key,free_confirmed=True,feedback=history,anchored=True),gate,True,daily_limit=daily_limit,regression=regression,expected_checks=checks)
        write_checkpoint(p,id,'result_persistence',result.get('status','UNKNOWN'),{'exit_code':result.get('exit_code')})
    except Exception as exc:
        result={'status':'FAIL','reason':'api_execution_failed','delivery':False}
        write_checkpoint(p,id,'api_request','FAIL',{'reason':'api_execution_failed'})
    try:
        persist(id,row,result)
    except Exception:
        write_checkpoint(p,id,'result_persistence','FAIL',{'reason':'receipt_write_failed'})
        raise RuntimeError('receipt_write_failed') from None
    return result

def main():
    p=private_dir()
    from production_admission import require_admission
    require_admission(p)
    cfg=json.loads(private_read(p/'service-config.json'))
    if cfg.get('free_only') is not True or cfg.get('billing_disabled_confirmed') is not True: raise ValueError('explicit free tier approval required')
    restricted=cfg.get('restricted_api_only') is True
    if restricted:
        from restricted_api import validate,admit as restricted_admit
        validate(cfg)
    q=ParallelBacklog(p/'service-backlog.db')
    from local_reuse_lane import authorize_local,execute_local
    from local_audit_lane import approved as audit_approved, admit as audit_admit, run as audit_run
    def approved(id,row):
        if restricted: restricted_admit(row)
        if row.get('lane')=='local-audit':
            if cfg.get('local_audit_enabled') is not True: raise ValueError('audit disabled')
            return audit_approved(p,id,row)
        if row.get('lane')=='local-reuse':
            if cfg.get('certified_reuse_enabled') is not True: raise ValueError('certified reuse disabled')
            return authorize_local(p,id,row)
        if 'reuse' in row: raise ValueError('reuse requires dedicated local approval path')
        task=row['task']; approval=row['approval']
        authorize(task,approval)
        if task['task_id']!=id or task['repository']!=row['repository'] or task['files']!=row['files'] or approval.get('disclosure') is not True: raise ValueError('scope')
        if task['suite'] not in ('node-budget','node-privacy','node-permission','node-pricing','python-failure-class'): raise ValueError('unsupported suite')
        root=Path(cfg['repositories'][task['repository']]).resolve()
        return task,approval,root
    def gate(staged):
        r=evaluate(staged,lambda s:acceptance(s,CHECKS,3),lambda s:acceptance(s,ADVERSARIAL,6))
        return dict(r['checks']['adversarial'],status=r['status'],checks=r['checks'])
    def persist(id,row,result):
        return persist_service_result(p,q,id,row,result)

    def recover(id,row,token):
        if 'cp' not in row: approved(id,row)
        if row.get('lane')=='local-reuse':
            from reuse_transaction import recover as recover_reuse
            return recover_reuse(p,id,row,token)
        envelope=json.loads(private_read(p/(id+'.service-result.json')))
        if envelope['token']!=token or envelope['task_digest']!=hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(): raise ValueError('receipt mismatch')
        return envelope['result']
    def local_reuse(id,row):
        approved(id,row)
        from reuse_transaction import execute as execute_reuse
        return execute_reuse(p,id,row,q)
    def local_audit(id,row):
        approved(id,row)
        result=audit_run(p,id,row)
        persist(id,row,result)
        return result
    def api(id,row):
        if restricted: restricted_admit(row)
        if 'reuse' in row: raise ValueError('reuse must not enter Gemini dispatch')
        if 'cp' in row:
            from cp_service import run
            result=run(p,row); persist(id,row,result); return result
        task,approval,root=approved(id,row)
        if restricted:
            from pinned_workspace import workspace
            with workspace(root,task,approval) as pinned:
                return execute_api_task(p,cfg,id,row,task,approval,pinned,gate,persist)
        return execute_api_task(p,cfg,id,row,task,approval,root,gate,persist)
    def scheduled(id,row):
        if 'cp' in row:
            if cfg.get('scheduled_docs_enabled') is True:
                from scheduled_cp_approval import authorize as authorize_cp
                authorize_cp(p/'scheduled-approvals',row)
            from cp_service import run
            result=run(p,row); persist(id,row,result); return result
        task,approval,root=approved(id,row)
        receipt=json.loads(private_read(p/(id+'.scheduled.json')))
        if receipt.get('nonce')!=task['nonce'] or receipt.get('task_id')!=id: raise ValueError('receipt identity')
        inv=inventory(root,task['commit'],task['files'],approval['files'])
        result=dispatch(receipt,inv,{task['suite']:set(task['files'])},{task['suite']:gate})
        result['edits']=receipt['edits']
        persist(id,row,result)
        return result
    # Scheduled tasks are admitted only after a receipt exists; no unofficial scheduling API.
    def deliver_completed():
        if cfg.get('github_delivery_enabled') is not True: return
        from github_write import GitHubWrite
        from delivery_plan import plan
        from delivery_transaction import deliver
        from contextlib import closing
        remote=GitHubWrite(private_read(p/'github-write.key').strip(),cfg['repositories'])
        for id,result in q.completed():
            if result['status']!='PASS' or (p/(id+'.delivered.json')).exists(): continue
            with closing(q.connect()) as c:
                row=json.loads(c.execute('SELECT payload FROM backlog WHERE id=?',(id,)).fetchone()[0])
            try:
                if row.get('lane') in ('local-reuse','local-audit'): continue
                if 'cp' in row:
                    if cfg.get('cp_delivery_enabled') is not True: continue
                    from cp_service import delivery_plan
                    receipt=deliver(delivery_plan(p,row,result),remote)
                else:
                    task,approval,root=approved(id,row)
                    if approval.get('delivery') is not True: continue
                    inv=inventory(root,task['commit'],task['files'],approval['files'])
                    receipt=deliver(plan(task,approval,result,inv),remote)
                private_write(p/(id+'.delivered.json'),json.dumps(receipt))
            except (ValueError,KeyError,OSError):
                continue
    from project_sync_cache import SyncCache
    sync_cache=SyncCache()
    def master_scheduled_rows():
        if cfg.get('local_master_enabled') is not True: return []
        from master_provisioning import load
        from qa_live_review import PIN,REPO
        from master_scheduled_adapter import adapt
        raw=sync_cache.read(REPO,PIN,'PRODUCT_MASTER_BACKLOG.md',p/'github-read.key')
        if raw is None: return []
        obj=load(p,raw)
        result=[]
        for row in master_rows(json.dumps({'schema':1,'tasks':obj['items']}),obj['approvals'],REPO):
            if row['lane']!='scheduled': continue
            id=row['task']['task_id']
            try:
                adapted=adapt(row,cfg['repositories'][REPO],p/'scheduled-approvals',cfg['master_test_paths'][id])
                result.append((id,adapted))
            except (ValueError,OSError,KeyError,TypeError): continue
        return sorted(result,key=lambda pair:(-pair[1]['priority'],pair[0]))
    doc_poll=[0.0]
    def admit():
        deliver_completed()
        if restricted and cfg.get('pending_api_doc_enabled') is True:
            import time
            if time.monotonic()>=doc_poll[0]:
                doc_poll[0]=time.monotonic()+60
                try:
                    from scheduled_doc import connect
                    from pending_api_doc import cycle
                    cycle(p,q,approved,connect(p))
                except Exception:
                    print('PENDING_API_DOC_ERR',file=sys.stderr,flush=True)
        if cfg.get('local_audit_enabled') is True:
            try: audit_admit(p,q)
            except (ValueError,OSError,KeyError,TypeError) as exc: print(f'AUDIT_ADMIT_ERR: {type(exc).__name__}',file=sys.stderr,flush=True)
        # HW24-HEARTBEAT-ADMIT-HOOK
        try:
            raw_limit = cfg.get('daily_limit', 2)
            lim = raw_limit if type(raw_limit) is int and 1 <= raw_limit <= MAX_DAILY_CALLS else 2
            emit_service_heartbeat(p, service_state='active', quota_used=current_quota_used(p/'ledger.db'), daily_limit=lim)
        except Exception as exc:
            print(f'HW24_HB_ERR: {type(exc).__name__}: {exc}', file=sys.stderr, flush=True)
        if cfg.get('cp_enabled') is True:
            from cp_service import rows
            cp_rows=list(rows(p,cfg))
            if cfg.get('scheduled_docs_enabled') is True:
                try:
                    from scheduled_doc import connect
                    from scheduled_service_cycle import cycle
                    from scheduled_cp_approval import authorize as authorize_cp
                    eligible=[]
                    for id,row in cp_rows:
                        if row['lane']!='scheduled': continue
                        try: eligible.append((id,authorize_cp(p/'scheduled-approvals',row)))
                        except (ValueError,OSError,KeyError,TypeError): continue
                    eligible.extend(master_scheduled_rows())
                    if len({id for id,row in eligible})!=len(eligible): raise ValueError('duplicate scheduled identity')
                    cycle(connect(p),p,q,eligible)
                except Exception as exc:
                    print(f'SCHEDULED_DOC_ERR: {type(exc).__name__}',file=sys.stderr,flush=True)
            for id,row in cp_rows:
                if row['lane']=='scheduled' and cfg.get('scheduled_docs_enabled') is True: continue
                if row['lane']=='scheduled':
                    from cp_capture import collect
                    collect(p,row)
                    if not (p/(id+'.proposal.json')).exists(): continue
                q.add_task(id,row)
        inbox=p/'approved-inbox'
        inbox.mkdir(mode=0o700,exist_ok=True)
        candidates=[]
        for f in sorted(inbox.glob('*.json')):
            try:
                row=json.loads(private_read(f))
                id=row['task']['task_id']
                if f.name!=id+'.json': raise ValueError('filename')
                candidates.append(row)
            except (ValueError,KeyError,TypeError,OSError):
                continue
        candidates.extend(cfg.get('tasks',[]))
        if cfg.get('local_master_enabled') is True:
            try:
                from master_provisioning import load
                from qa_live_review import PIN,REPO
                raw=sync_cache.read(REPO,PIN,'PRODUCT_MASTER_BACKLOG.md',p/'github-read.key')
                if raw is not None:
                    obj=load(p,raw)
                    from scheduled_master_selection import select
                    # Scheduled master rows use the Docs cycle exclusively.
                    candidates.extend(r for r in master_rows(json.dumps({'schema':1,'tasks':obj['items']}),obj['approvals'],REPO) if r['lane']=='free-api')
            except (ValueError,OSError,KeyError,TypeError) as exc:
                print(f'LOCAL_MASTER_ERR: {type(exc).__name__}',file=sys.stderr,flush=True)
        for repo,root in cfg.get('repositories',{}).items():
            if repo not in cfg.get('master_backlog_repositories',[]): continue
            try:
                pin=cfg.get('master_backlog_pins',{}).get(repo)
                if not pin: continue
                manifest=sync_cache.read(repo,pin,'WORKER_TASKS.json',p/'github-read.key')
                if manifest is None: continue
                approvals=json.loads(private_read(p/'master-approvals.json'))
                candidates.extend(master_rows(manifest,approvals,repo))
            except (ValueError,KeyError,TypeError,OSError):
                continue
            except Exception as exc:
                print(f'MASTER_BACKLOG_ERR: {type(exc).__name__}',file=sys.stderr,flush=True)
        feed_approved(q,candidates,approved,lambda id,row: row['lane']!='scheduled' or (p/(id+'.scheduled.json')).exists())
    def recover_ledger():
        from ledger import Ledger
        return Ledger(p/'ledger.db').recover_abandoned()
    def recover_startup_attempts():
        from live_attempt_gate import Attempts
        Attempts(p/'ledger.db').recover()
        return recover_ledger()
    stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT): signal.signal(sig,lambda *_:stop.set())
    startup=[True]
    def recover_locked():
        if startup[0]:
            recover_startup_attempts()
            startup[0]=False
        else: recover_ledger()
    handlers={'free-api':api} if restricted else {'free-api':api,'scheduled':scheduled,'local-reuse':local_reuse,'local-audit':local_audit}
    Orchestrator(q,handlers,p/'service.lock',recover_result=recover,recover_ledger=recover_locked).serve(stop,admit=admit)
if __name__=='__main__':main()

def run_service_cycle(cfg_dir, cfg=None, tasks=None, executor=None, service_state="active", quota_used=0, daily_limit=48, seq=None):
    cfg_path = Path(cfg_dir)
    cfg = cfg or {}
    daily_limit = int(cfg.get("daily_limit", daily_limit))
    if daily_limit < 1 or daily_limit > 450:
        daily_limit = 48
    health = check_heartbeat_health(cfg_path)
    last_error = None
    processed = []
    if health.get("stale"):
        last_error = f"stale_heartbeat_{health.get('age_sec')}s"
        write_checkpoint(cfg_path, "WORKER-HEARTBEAT", "heartbeat_check", "FAIL", {"reason": last_error})
    for task in (tasks or []):
        tid = task.get("id", "UNKNOWN")
        write_checkpoint(cfg_path, tid, "api_request", "STARTED", {"suite": task.get("suite")})
        try:
            res = executor(task) if executor else {"status": "SKIPPED", "exit_code": 0}
            write_checkpoint(cfg_path, tid, "result_persistence", res.get("status", "UNKNOWN"), {"exit_code": res.get("exit_code")})
            processed.append({"id": tid, "status": res.get("status", "UNKNOWN")})
        except Exception as exc:
            last_error = str(exc)
            write_checkpoint(cfg_path, tid, "api_request", "FAIL", {"reason": last_error})
            processed.append({"id": tid, "status": "FAIL", "error": last_error})
    status_doc = emit_service_heartbeat(cfg_path, service_state=service_state, quota_used=quota_used, daily_limit=daily_limit, seq=seq)
    return {
        "processed_count": len(processed),
        "processed": processed,
        "last_error": last_error,
        "heartbeat_seq": (status_doc.get("latest") or {}).get("seq"),
    }
