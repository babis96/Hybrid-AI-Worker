import json,sqlite3,time,argparse
from pathlib import Path
from contextlib import closing
def inspect(root):
    root=Path(root).resolve()
    cfg=json.loads((root/'service-config.json').read_text())
    if cfg.get('free_only') is not True or cfg.get('billing_disabled_confirmed') is not True or cfg.get('github_delivery_enabled') is True: raise ValueError('unsafe configuration')
    states={}
    for name,table in [('service-backlog.db','backlog'),('ledger.db','tasks')]:
        with closing(sqlite3.connect((root/name).as_uri()+'?mode=ro',uri=True,timeout=5)) as c:
            if c.execute('PRAGMA quick_check').fetchone()!=('ok',): raise ValueError('database integrity')
            states[name]=dict(c.execute('SELECT state,count(*) FROM '+table+' GROUP BY state'))
    path=root/'WORKER_STATUS.json'
    age=time.time()-path.stat().st_mtime
    latest=json.loads(path.read_text()).get('latest') or {}
    seq=latest.get('seq')
    if type(seq) is not int or seq<1 or not 0<=age<=120: raise ValueError('heartbeat stale or invalid')
    return {'seq':seq,'age_seconds':round(age,2),'states':states}
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',default=str(Path.home()/'.config/hybrid-worker')); a=p.parse_args()
    print(json.dumps(inspect(a.root),sort_keys=True))
