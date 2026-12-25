REPO='babis96/Hybrid-AI-Worker'
DISABLED=('cp_enabled','scheduled_docs_enabled','local_audit_enabled','certified_reuse_enabled','local_master_enabled','github_delivery_enabled','cp_delivery_enabled')
def validate(cfg):
    if cfg.get('restricted_api_only') is not True: raise ValueError('restricted mode required')
    if cfg.get('free_only') is not True or cfg.get('billing_disabled_confirmed') is not True: raise ValueError('free policy')
    if any(cfg.get(k) is not False for k in DISABLED): raise ValueError('other lanes must be disabled')
    if cfg.get('master_backlog_repositories') or cfg.get('tasks'): raise ValueError('inbox only')
    if set(cfg.get('repositories',{}))!={REPO}: raise ValueError('public repository only')
    limit=cfg.get('daily_limit')
    if type(limit) is not int or not 1<=limit<=450: raise ValueError('quota')
def admit(row):
    if row.get('lane')!='free-api' or 'cp' in row or 'reuse' in row: raise ValueError('restricted lane')
    if row.get('repository')!=REPO or row['task']['repository']!=REPO: raise ValueError('repository')
    if row['approval'].get('delivery') is not False: raise ValueError('delivery denied')
    if row['task']['suite'] not in ('node-permission','python-failure-class'): raise ValueError('unsupported restricted suite')
    if row['task']['suite']=='python-failure-class' and row['task']['files']!=['real_dispatch.py']: raise ValueError('Python scope')
