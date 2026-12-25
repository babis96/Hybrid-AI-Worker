import json,sys,sqlite3
from pathlib import Path
from contextlib import closing
from restricted_api import validate,admit
from oauth_transport import private_read
from release_transaction import schema
from approved_scope import authorize
from pinned_inventory import inventory
def inspect(root):
    cfg=json.loads(private_read(root/'service-config.json'))
    validate(cfg)
    if not private_read(root/'gemini.key').strip(): raise ValueError('missing key')
    for name in ('ledger.db','service-backlog.db'): schema(root/name)
    eligible=[]
    for f in sorted((root/'approved-inbox').glob('*.json')):
        try:
            row=json.loads(private_read(f)); admit(row)
            task=row['task']; approval=row['approval']; authorize(task,approval)
            if f.name!=task['task_id']+'.json': continue
            inventory(Path(cfg['repositories'][task['repository']]),task['commit'],task['files'],approval['files'])
            eligible.append(task['task_id'])
        except (ValueError,OSError,KeyError,TypeError): continue
    return {'eligible':eligible,'deployment_allowed':False,'blockers':['rollback certification required']+([] if eligible else ['no eligible approved tasks'])}
if __name__=='__main__':
    print(json.dumps(inspect(Path(sys.argv[1])),indent=2))
    sys.exit(2)
