def feed_approved(queue,rows,authorize,ready):
    pending=[]
    for row in rows:
        try:
            id=row['task']['task_id']
            authorize(id,row)
            if not ready(id,row): continue
            priority=row.get('priority',0)
            deps=row.get('dependencies',[])
            if type(priority) is not int or not -100<=priority<=100: raise ValueError('priority')
            if type(deps) is not list or any(type(d) is not str for d in deps): raise ValueError('dependencies')
            pending.append((id,row,priority,deps))
        except (ValueError,KeyError,TypeError,OSError): continue
    admitted=[]
    while pending:
        deferred=[]
        for id,row,priority,deps in pending:
            try:
                queue.add_task(id,row,priority,deps)
                admitted.append(id)
            except ValueError as exc:
                if str(exc)=='unknown dependency': deferred.append((id,row,priority,deps))
        if len(deferred)==len(pending): break
        pending=deferred
    return admitted
