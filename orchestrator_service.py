from shared_budget import MAX_DAILY_CALLS
import json,signal,threading,hashlib
from pathlib import Path
from oauth_transport import private_dir,private_read,private_write
from parallel_backlog import ParallelBacklog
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

def main():
    p=private_dir()
    cfg=json.loads(private_read(p/'service-config.json'))
    if cfg.get('free_only') is not True or cfg.get('billing_disabled_confirmed') is not True: raise ValueError('explicit free tier approval required')
    if cfg.get('self_development_enabled') is True:
        from self_queue import SelfQueue
        from self_promotion import parallelism
        self_slots=parallelism(cfg.get('self_parallelism',1))
        q=SelfQueue(p/'service-backlog.db', self_parallelism=self_slots)
    else:
        self_slots=1
        q=ParallelBacklog(p/'service-backlog.db')
    def approved(id,row):
        task=row['task']; approval=row['approval']
        authorize(task,approval)
        if task['task_id']!=id or task['repository']!=row['repository'] or task['files']!=row['files'] or approval.get('disclosure') is not True: raise ValueError('scope')
        if task['suite']!='node-budget': raise ValueError('unsupported suite')
        root=Path(cfg['repositories'][task['repository']]).resolve()
        return task,approval,root
    def gate(staged):
        r=evaluate(staged,lambda s:acceptance(s,CHECKS,3),lambda s:acceptance(s,ADVERSARIAL,6))
        return dict(r['checks']['adversarial'],status=r['status'],checks=r['checks'])
    def persist(id,row,result):
        from contextlib import closing
        with closing(q.connect()) as c:
            token=c.execute("SELECT token FROM backlog WHERE id=? AND state='RUNNING'",(id,)).fetchone()
        if not token: raise ValueError('missing reservation')
        envelope={'token':token[0],'task_digest':hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(),'result':result}
        private_write(p/(id+'.service-result.json'),json.dumps(envelope))
    def recover(id,row,token):
        if 'cp' not in row and 'self_task' not in row: approved(id,row)
        envelope=json.loads(private_read(p/(id+'.service-result.json')))
        if envelope['token']!=token or envelope['task_digest']!=hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(): raise ValueError('receipt mismatch')
        return envelope['result']
    def api(id,row):
        if 'self_task' in row:
            from self_development import run_task
            try:
                local_cfg=dict(cfg, _self_attempt=q.self_attempt(id), _self_repair=q.self_repair_attempt(id))
                result=run_task(p,local_cfg,id,row)
            except Exception as e:
                if str(e) in ('free provider capacity exhausted','no verified free provider'):
                    return {'status':'DEFERRED','reason':'capacity' if 'capacity' in str(e) else 'provider'}
                # Keep private exception text out of the shared log.
                known=('free provider capacity exhausted','no verified free provider',
                       'sandbox unavailable','expected baseline failure not demonstrated')
                reason=str(e) if str(e) in known else type(e).__name__
                result={'status':'FAIL','reason':reason}
            if result.get('status')=='FAIL' and 'reason' not in result:
                result['reason']='candidate tests failed'
            if q.self_repair_attempt(id):
                result['repair_attempt']=q.self_repair_attempt(id)
            persist(id,row,result); return result
        if 'cp' in row:
            from cp_service import run
            result=run(p,row); persist(id,row,result); return result
        task,approval,root=approved(id,row)
        key=private_read(p/'gemini.key').strip()
        result=execute(task,approval,root,p/'ledger.db',lambda payload,history:generate(payload,key,free_confirmed=True,feedback=history,anchored=True),gate,True,daily_limit=MAX_DAILY_CALLS)
        persist(id,row,result)
        return result
    def scheduled(id,row):
        if 'cp' in row:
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
                if 'self_task' in row: continue  # Local feature ref only.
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
    import time
    self_check=[0.0]
    self_published=set()
    health_check=[0.0]
    health_published=set()
    def admit():
        deliver_completed()
        if time.monotonic()-health_check[0]>=900:
            health_check[0]=time.monotonic()
            try:
                from multi_models import publish_health
                publish_health(p,cfg,health_published)
            except Exception as e:
                print('Multi-model health publication deferred:',type(e).__name__,flush=True)
        if cfg.get('self_development_enabled') is True and time.monotonic()-self_check[0]>=30:
            self_check[0]=time.monotonic()
            try:
                from self_development import admit as self_admit, publish_results
                self_admit(q,p,cfg)
                publish_results(q,p,cfg,self_published)
            except Exception as e:
                print('Self-development paused:',type(e).__name__,flush=True)
        if cfg.get('cp_enabled') is True:
            from cp_service import rows
            for id,row in rows(p,cfg):
                if row['lane']=='scheduled':
                    if cfg.get('scheduled_doc_enabled') is True:
                        from scheduled_doc import connect,publish,receive
                        from contextlib import closing
                        with closing(q.connect()) as c:
                            existing=c.execute('SELECT state FROM backlog WHERE id=?',(id,)).fetchone()
                        if existing:
                            if existing[0] in ('PASS','FAIL'):
                                from scheduled_doc import finalize
                                result=dict(q.completed()).get(id)
                                if result: finalize(connect(p),p,row,result)
                            continue
                        store=connect(p)
                        publish(store,p,row)
                        for f in Path(cfg['scheduled_downloads']).glob('cp003-proposal*.txt'):
                            if f.is_symlink() or not f.is_file() or f.stat().st_size>65536: continue
                            try:
                                receive(p,row,f.read_text().strip())
                                break
                            except (ValueError,TypeError,KeyError,OSError): continue
                    else:
                        from cp_capture import collect
                        collect(p,row)
                    if not (p/(id+'.proposal.json')).exists(): continue
                q.add_task(id,row)
        inbox=p/'approved-inbox'
        inbox.mkdir(mode=0o700,exist_ok=True)
        for f in sorted(inbox.glob('*.json')):
            try:
                row=json.loads(private_read(f))
                id=row['task']['task_id']
                approved(id,row)
                if f.name!=id+'.json': raise ValueError('filename')
                if row['lane']=='scheduled' and not (p/(id+'.scheduled.json')).exists(): continue
                q.add_task(id,row)
            except (ValueError,KeyError,TypeError,OSError):
                continue
        for row in cfg.get('tasks',[]):
            id=row['task']['task_id']
            approved(id,row)
            if row['lane']=='scheduled' and not (p/(id+'.scheduled.json')).exists(): continue
            q.add_task(id,row)
    admit()
    stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT): signal.signal(sig,lambda *_:stop.set())
    Orchestrator(q,{'free-api':api,'scheduled':scheduled},p/'service.lock',
                 recover_result=recover,lane_limits={'free-api':self_slots}).serve(stop,admit=admit)
if __name__=='__main__':main()
