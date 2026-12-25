import tempfile,unittest
from pathlib import Path
from live_attempt_gate import Attempts,certify,execute,digest
from shared_budget import reserve
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator

class LiveAttemptTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'ledger.db'
    def test_recovery_no_replay(self):
        a=Attempts(self.db)
        self.assertTrue(a.start('x'))
        self.assertFalse(a.start('x'))
        self.assertEqual(Attempts(self.db).recover(),1)
        self.assertFalse(a.start('x'))
        with self.assertRaises(ValueError): a.finish('x',{})
    def test_false_pass(self):
        for checks in ({},{'a':{'status':'PASS','exit_code':False,'executed':True}},{'a':{'status':'PASS','exit_code':0,'executed':False}}):
            self.assertFalse(certify(['a'],{'status':'PASS','candidate_sha256':'x','checks':checks},'x'))
    def test_mocked_repair_and_next(self):
        q=ParallelBacklog(Path(self.tmp.name)/'queue.db')
        calls=[]
        def authorize(t,a):
            if a is not True: raise ValueError('approval')
        def generate(t,a,n,h):
            self.assertTrue(reserve(self.db,digest([t,n]),daily_limit=450))
            calls.append((t,n))
            return [t,n]
        def evaluate(c):
            return {'status':'PASS'} if c[1]==2 else {'status':'FAIL','failure_class':'assertion_failure'}
        def regression(c):
            return {'status':'PASS','candidate_sha256':digest(c),'checks':{'all':{'status':'PASS','exit_code':0,'executed':True}}}
        def handler(i,p):
            return execute(i,p['approved'],self.db,authorize,generate,evaluate,regression,['all'])
        for i,deps in [('a',()),('b',('a',))]:
            q.add_task(i,{'lane':'free-api','repository':'fixture','files':['x.py'],'approved':True},deps=deps)
        o=Orchestrator(q,{'free-api':handler},Path(self.tmp.name)/'lock')
        self.assertTrue(o.tick('free-api'))
        self.assertTrue(o.tick('free-api'))
        self.assertFalse(o.tick('free-api'))
        self.assertEqual(calls,[('a',1),('a',2),('b',1),('b',2)])
        self.assertEqual([r['status'] for _,r in q.completed()],['PASS','PASS'])
    def test_regression_failure_blocks_pass(self):
        result=execute('a',True,self.db,lambda *a:None,lambda *a:'candidate',lambda c:{'status':'PASS'},lambda c:{'status':'PASS'},['all'])
        self.assertEqual(result['status'],'FAIL')
