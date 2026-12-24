def deliver(plan,remote):
    # Transport must enforce private repository and atomic expected-parent update.
    if remote.is_private(plan['repository']) is not True: raise ValueError('private repository required')
    head=remote.head(plan['repository'],plan['branch'])
    if head!=plan['parent']:
        if remote.matches(plan,head): return {'status':'DELIVERED','commit':head,'replayed':True}
        raise ValueError('branch advanced')
    commit=remote.compare_and_swap(plan)
    if remote.head(plan['repository'],plan['branch'])!=commit or not remote.matches(plan,commit): raise ValueError('delivery verification failed')
    return {'status':'DELIVERED','commit':commit,'replayed':False}
