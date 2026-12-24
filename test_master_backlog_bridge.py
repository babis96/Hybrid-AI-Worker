import unittest,json,hashlib
from test_pinned_provider import PinnedTests
from master_backlog_bridge import rows
from backlog_feeder import feed_approved
from approved_scope import authorize
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
from real_dispatch import execute

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()

class MasterBridgeTests(unittest.TestCase):
    def test_pipeline(self):
        f=PinnedTests('test_pinned'); f.setUp()
        try:
            item=dict(task=f.t,lane='free-api',priority=10,dependencies=[])
            f.a['manifest_item_sha256']=digest(item)
            raw=json.dumps(dict(schema=1,tasks=[item]))
            self.assertEqual(rows(raw,{},f.t['repository']),[])
            self.assertEqual(rows(raw,{'T':f.a},'foreign'),[])
            changed=dict(item,priority=99)
            self.assertEqual(rows(json.dumps(dict(schema=1,tasks=[changed])),{'T':f.a},f.t['repository']),[])
            candidates=rows(raw,{'T':f.a},f.t['repository'])
            q=ParallelBacklog(f.root/'queue.db')
            feed_approved(q,candidates,lambda id,r:authorize(r['task'],r['approval']),lambda *_:True)
            calls=[]
            def provider(payload,history):
                calls.append(history)
                return json.dumps([dict(path='a.py',before_sha256=hashlib.sha256(b'x=1').hexdigest(),old='1',new='2' if history else '3')])
            def gate(staged):
                ok=staged['a.py']==b'x=2'
                return dict(status='PASS' if ok else 'FAIL',exit_code=0 if ok else 1)
            def run(id,r):
                return execute(r['task'],r['approval'],f.root,f.root/'budget.db',provider,gate,True)
            o=Orchestrator(q,{'free-api':run},f.root/'lock')
            self.assertTrue(o.tick('free-api'))
            self.assertEqual(q.completed()[0][1]['status'],'PASS')
            self.assertEqual(len(calls),2)
            feed_approved(q,candidates,lambda id,r:authorize(r['task'],r['approval']),lambda *_:True)
            self.assertFalse(o.tick('free-api'))
            self.assertEqual(len(calls),2)
        finally: f.doCleanups()
