import json,sqlite3
from pathlib import Path
from contextlib import closing
from oauth_transport import private_read
def inspect(root):
    root=Path(root).resolve()
    with closing(sqlite3.connect((root/'service-backlog.db').as_uri()+'?mode=ro',uri=True)) as c:
        queue=dict(c.execute('SELECT id,state FROM backlog'))
    with closing(sqlite3.connect((root/'ledger.db').as_uri()+'?mode=ro',uri=True)) as c:
        reserved=c.execute("SELECT id,nonce FROM tasks WHERE state='RESERVED'").fetchall()
    inbox={}
    for f in sorted((root/'approved-inbox').glob('*.json')):
        try:
            row=json.loads(private_read(f))
            id=row['task']['task_id']
            if f.name!=id+'.json': raise ValueError('identity')
            inbox[id]=queue.get(id,'NOT_ADMITTED')
        except (ValueError,KeyError,TypeError,OSError): inbox[f.stem]='INVALID'
    return {'inbox':inbox,'queue':queue,'reserved_count':len(reserved),'automatic_replay':False}
if __name__=='__main__':
    print(json.dumps(inspect(Path.home()/'.config/hybrid-worker'),sort_keys=True))
