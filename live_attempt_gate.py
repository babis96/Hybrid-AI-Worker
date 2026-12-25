"""Durable attempt journal and strict independent regression admission."""
import sqlite3,json,hashlib
from contextlib import closing

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()

class Attempts:
    def __init__(self,db):
        self.db=db
        with closing(sqlite3.connect(db)) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS live_attempts(identity TEXT PRIMARY KEY, state TEXT NOT NULL, evidence TEXT)")
    def start(self,identity):
        with closing(sqlite3.connect(self.db,timeout=10)) as c,c:
            c.execute("BEGIN IMMEDIATE")
            return c.execute("INSERT OR IGNORE INTO live_attempts VALUES (?,'STARTED',NULL)",(identity,)).rowcount==1
    def finish(self,identity,evidence):
        with closing(sqlite3.connect(self.db,timeout=10)) as c,c:
            if c.execute("UPDATE live_attempts SET state='FINISHED',evidence=? WHERE identity=? AND state='STARTED'",(json.dumps(evidence,sort_keys=True,allow_nan=False),identity)).rowcount!=1:
                raise ValueError('attempt not reserved')
    def recover(self):
        with closing(sqlite3.connect(self.db,timeout=10)) as c,c:
            return c.execute("UPDATE live_attempts SET state='INTERRUPTED' WHERE state='STARTED'").rowcount

def certify(expected,report,candidate_digest):
    if not expected or len(set(expected))!=len(expected): return False
    if type(report) is not dict or report.get('candidate_sha256')!=candidate_digest or report.get('status')!='PASS': return False
    checks=report.get('checks')
    if type(checks) is not dict or set(checks)!=set(expected): return False
    return all(type(v) is dict and v.get('status')=='PASS' and type(v.get('exit_code')) is int and v['exit_code']==0 and v.get('executed') is True for v in checks.values())

def execute(task,approval,db,authorize,generate,evaluate,regression,expected):
    """Callbacks must be trusted host adapters; never accept candidate-reported certification."""
    authorize(task,approval)
    journal=Attempts(db)
    history=[]
    for attempt in (1,2):
        authorize(task,approval)
        identity=digest([task,attempt])
        if not journal.start(identity): raise ValueError('attempt already consumed')
        candidate=generate(task,approval,attempt,tuple(history))
        fingerprint=digest(candidate)
        result=evaluate(candidate)
        if result.get('status')=='PASS':
            report=regression(candidate)
            passed=certify(expected,report,fingerprint)
            receipt={'status':'PASS' if passed else 'FAIL','candidate_sha256':fingerprint,'regression':report,'delivery':False}
            journal.finish(identity,receipt)
            return receipt
        journal.finish(identity,{'status':'FAIL','candidate_sha256':fingerprint,'evaluation':result})
        if result.get('status')!='FAIL' or result.get('failure_class')!='assertion_failure': break
        history.append(result)
    return {'status':'FAIL','delivery':False}
