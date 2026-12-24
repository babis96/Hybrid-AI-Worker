import re,json,hashlib
from approved_scope import authorize

def candidates(raw):
    section=raw.split('## Canonical business requirements in existing dependency order',1)[1].split('\n## ',1)[0]
    result={}
    for line in section.splitlines():
        if not re.match(r'^\|\s*\d+\s*\|',line): continue
        cols=[x.strip() for x in line.strip().strip('|').split('|')]
        if len(cols)!=8: raise ValueError('canonical row')
        order,id,phase,dep,objective,anchor,disposition,status=cols
        if not re.fullmatch(r'(QBE|APQA|UEA|ECJA|RIE)-\d{3}',id) or id in result: raise ValueError('identity')
        result[id]=dict(id=id,order=int(order),phase=phase,dependencies=[] if dep=='none' else [dep],objective=objective,status=status)
    return result

def manifest(raw,items,approvals):
    catalog=candidates(raw)
    accepted=[]
    for item in items:
        t=item['task']; id=t['task_id']
        c=catalog[id]
        if c['status']!='UNVERIFIED' or t['objective']!=c['objective'] or item['dependencies']!=c['dependencies']: raise ValueError('backlog mismatch')
        if t['repository']!='babis96/QA-Workstation-': raise ValueError('repository')
        a=approvals[id]
        authorize(t,a)
        digest=hashlib.sha256(json.dumps(item,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if a.get('manifest_item_sha256')!=digest or a.get('disclosure') is not True: raise ValueError('approval')
        accepted.append(item)
    return dict(schema=1,tasks=accepted)
