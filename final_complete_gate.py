import json,sys,sqlite3
from contextlib import closing
from oauth_transport import private_dir,private_read
from scheduled_doc import connect
from qa_master_bootstrap import catalog

def inspect(p):
    cfg=json.loads(private_read(p/'service-config.json'))
    blockers=[]
    if cfg.get('free_only') is not True or cfg.get('billing_disabled_confirmed') is not True: blockers.append('free-tier policy')
    if cfg.get('github_delivery_enabled') is not False: blockers.append('delivery must be disabled')
    if not cfg.get('master_backlog_pins',{}).get('babis96/QA-Workstation-'): blockers.append('master pin configuration')
    if cfg.get('scheduled_docs_enabled') is not True: blockers.append('scheduled docs disabled')
    for name in ('master-approvals.json','master-scheduled-items.json'):
        if not (p/name).exists(): blockers.append(name)
    with closing(sqlite3.connect((p/'service-backlog.db').as_uri()+'?mode=ro',uri=True)) as c:
        states=dict(c.execute('SELECT id,state FROM backlog'))
    if states.get('QBE-001')!='PASS': blockers.append('full QBE-001 acceptance')
    store=connect(p)
    pending=store.pending()
    if pending: blockers.append('pending occupied: reconcile before publication')
    blockers.extend(['scheduled CP approval adapter not certified','live Gemini receipt roundtrip not certified','production rollback compatibility not certified'])
    return {'catalog_tasks':len(catalog()),'docs_connected':True,'pending_empty':not pending,'blockers':blockers,'deployment_allowed':False}

if __name__=='__main__':
    print(json.dumps(inspect(private_dir()),indent=2))
    sys.exit(2)
