from pathlib import Path
from approved_scope import authorize
from scheduled_cp_approval import authorize as authorize_cp

def adapt(row,root,approval_dir,test_path):
    t=row['task']
    authorize(t,row['approval'])
    if row['lane']!='scheduled' or row['approval'].get('disclosure') is not True or row['approval'].get('delivery') is not False or len(t['files'])!=1: raise ValueError('unsupported scheduled scope')
    if not isinstance(test_path,str) or test_path in t['files']: raise ValueError('independent test path required')
    cp={'id':t['task_id'],'path':t['files'][0],'test':test_path,'objective':t['objective']}
    result={'lane':'scheduled','repository':t['repository'],'files':t['files'],'cp':cp,'commit':t['commit'],'root':str(Path(root).resolve()),'priority':row['priority'],'dependencies':row['dependencies']}
    return authorize_cp(approval_dir,result)
