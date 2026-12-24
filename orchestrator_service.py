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
    daily_limit=cfg.get('daily_limit',MAX_DAILY_CALLS)
    if type(daily_limit) is not int or not 1<=daily_limit<=500: raise ValueError('daily limit')
    daily_limit=min(daily_limit,MAX_DAILY_CALLS)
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
        if 'cp' not in row: approved(id,row)
        envelope=json.loads(private_read(p/(id+'.service-result.json')))
        if envelope['token']!=token or envelope['task_digest']!=hashlib.sha256(json.dumps(row,sort_keys=True).encode()).hexdigest(): raise ValueError('receipt mismatch')
        return envelope['result']
    def api(id,row):
        if 'cp' in row:
            from cp_service import run
            result=run(p,row,daily_limit=daily_limit); persist(id,row,result); return result
        task,approval,root=approved(id,row)
        key=private_read(p/'gemini.key').strip()
        result=execute(task,approval,root,p/'ledger.db',lambda payload,history:generate(payload,key,free_confirmed=True,feedback=history,anchored=True),gate,True,daily_limit=daily_limit)
        persist(id,row,result)
        return result
    def scheduled(id,row):
        if 'cp' in row:
            from cp_service import run
            result=run(p,row,daily_limit=daily_limit); persist(id,row,result); return result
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
    def admit():
        deliver_completed()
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
    publisher = None
    if cfg.get('status_enabled') is True:
        from worker_status import loop, REPO
        from github_write import GitHubWrite
        remote = GitHubWrite(private_read(p/'github-write.key').strip(), [REPO])
        publisher = threading.Thread(target=loop, args=(stop,q,p/'ledger.db',daily_limit,remote), daemon=True)
        publisher.start()
    try:
        Orchestrator(q,{'free-api':api,'scheduled':scheduled},p/'service.lock',recover_result=recover).serve(stop,admit=admit)
    finally:
        stop.set()
        if publisher: publisher.join(timeout=5)
if __name__=='__main__':main()
