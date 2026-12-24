"""Pure planning policy; no execution or network access."""
import hashlib,json,re
from pathlib import PurePosixPath
def path_ok(p):
    return isinstance(p,str) and len(p)<=240 and bool(re.fullmatch(r'[A-Za-z0-9_./-]+',p)) and all(x not in ('','.','..','.git') for x in p.split('/')) and not p.startswith('/') and PurePosixPath(p).suffix in ('.py','.js','.mjs','.ts','.json','.md')
def plan(task,inventory,policy):
    if set(task)!={'task_id','nonce','revision','objective','files','suite'}: raise ValueError('task shape')
    if not all(isinstance(task[k],str) and re.fullmatch('[A-Za-z0-9_-]{1,80}',task[k]) for k in ('task_id','nonce')) or type(task['revision']) is not int or task['revision']<1: raise ValueError('identity')
    if not isinstance(task['objective'],str) or not 1<=len(task['objective'])<=2000: raise ValueError('objective')
    files=task['files']
    if not isinstance(files,list) or not 1<=len(files)<=8 or not all(path_ok(p) for p in files) or len(set(files))!=len(files): raise ValueError('files')
    if task['suite'] not in policy['suites']: raise ValueError('suite')
    selected={}
    for p in files:
        if p not in policy['files'] or p not in inventory: raise ValueError('file scope')
        raw=inventory[p]
        if not isinstance(raw,bytes) or len(raw)>65536: raise ValueError('file size')
        raw.decode('utf-8')
        selected[p]=hashlib.sha256(raw).hexdigest()
    return {'task':task,'sources':selected,'suite':task['suite']}
def validate_patch(plan,patch,inventory):
    if not isinstance(patch,list) or not 1<=len(patch)<=8: raise ValueError('patch size')
    result={}
    for op in patch:
        if set(op)!={'path','before_sha256','replacement'}: raise ValueError('operation')
        p=op['path']
        if p not in plan['sources'] or p in result: raise ValueError('path')
        if op['before_sha256']!=plan['sources'][p] or hashlib.sha256(inventory[p]).hexdigest()!=op['before_sha256']: raise ValueError('stale source')
        s=op['replacement']
        if not isinstance(s,str) or len(s.encode())>65536 or '\x00' in s: raise ValueError('replacement')
        if s.encode()==inventory[p]: raise ValueError('no change')
        result[p]=s.encode()
    return result
def evaluate(exit_code,executed,expected):
    if type(exit_code) is not int or type(executed) is not int or type(expected) is not int or expected<1 or executed<0: raise ValueError('evidence')
    return 'PASS' if exit_code==0 and executed==expected else 'FAIL'
