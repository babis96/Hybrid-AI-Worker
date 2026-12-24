from qa_master_import import manifest
from master_backlog_bridge import rows
from contextlib import closing
import json

def select(raw,items,approvals,queue):
    validated=manifest(raw,items,approvals)
    candidates=rows(json.dumps(validated),approvals,'babis96/QA-Workstation-')
    with closing(queue.connect()) as c:
        states=dict(c.execute('SELECT id,state FROM backlog'))
    eligible=[]
    for row in candidates:
        id=row['task']['task_id']
        if row['lane']!='scheduled' or id in states: continue
        if type(row['priority']) is not int or not -100<=row['priority']<=100: continue
        if not all(states.get(d)=='PASS' for d in row['dependencies']): continue
        eligible.append(row)
    return sorted(eligible,key=lambda r:(-r['priority'],r['task']['task_id']))
