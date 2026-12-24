def expand(source,old,new):
    if not all(isinstance(x,str) for x in (source,old,new)) or not old or old==new or source.count(old)!=1:
        raise ValueError('ambiguous edit')
    result=source.replace(old,new,1)
    if len(result.encode())>65536: raise ValueError('size')
    return result
def discovery_patch(source,replacement):
    old="  testDir: 'tests',"
    new=old+"\n  testMatch: '**/*.spec.ts',"
    if replacement!=new: raise ValueError('unexpected edit')
    return expand(source,old,new)
