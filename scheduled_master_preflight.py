import json
from contextlib import closing
from oauth_transport import private_dir,private_read
from qa_master_import import candidates
from scheduled_master_selection import select
from project_sync import read_pinned
import sqlite3

def main():
    p=private_dir()
    cfg=json.loads(private_read(p/'service-config.json'))
    repo='babis96/QA-Workstation-'
    pin=cfg.get('master_backlog_pins',{}).get(repo)
    print('MASTER_PIN_CONFIGURED:',bool(pin))
    print('SCHEDULED_DOCS_ENABLED:',cfg.get('scheduled_docs_enabled') is True)
    for name in ('master-approvals.json','master-scheduled-items.json'):
        print(name, 'PRESENT' if (p/name).exists() else 'MISSING')
    with closing(sqlite3.connect((p/'service-backlog.db').as_uri()+'?mode=ro',uri=True)) as c:
        print('QBE001_STATE:',c.execute("SELECT state FROM backlog WHERE id='QBE-001'").fetchone())
    if not pin or not (p/'master-approvals.json').exists() or not (p/'master-scheduled-items.json').exists():
        print('BLOCKED: missing pinned master or explicit scheduled approvals')
        return
    print('Approval inputs present; validate scope before publication.')
if __name__=='__main__': main()
