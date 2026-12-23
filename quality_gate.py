def evaluate(staged,acceptance,adversarial):
    results={}
    for name,runner in (('acceptance',acceptance),('adversarial',adversarial)):
        result=runner(dict(staged))
        if not isinstance(result,dict) or result.get('status') not in ('PASS','FAIL'): raise ValueError('invalid QA result')
        results[name]=result
    return {'status':'PASS' if all(x['status']=='PASS' for x in results.values()) else 'FAIL','checks':results}
