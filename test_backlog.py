import unittest,tempfile,sys,subprocess,shutil,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from backlog import Backlog
from task_router import step
class BacklogTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.path=Path(d.name)/'db'; self.b=Backlog(self.path)
    def test_sequence(self):
        node=shutil.which('node')
        self.assertIsNotNone(node)
        def run(cmd):
            return {'status':'PASS' if subprocess.run(cmd,capture_output=True,timeout=5).returncode==0 else 'FAIL'}
        routes={
          'python':(lambda x:{'x':int(x)},lambda s:run([sys.executable,'-I','-c',f'assert {s["x"]}==2']),lambda s:run([sys.executable,'-I','-c',f'assert -{s["x"]}==-2'])),
          'node':(lambda x:{'x':int(x)},lambda s:run([node,'-e',f'if({s["x"]}!==2)process.exit(1)']),lambda s:run([node,'-e',f'if(-{s["x"]}!==-2)process.exit(1)'])),
          'json':(lambda x:json.loads(x),lambda s:{'status':'PASS' if s['enabled'] is True else 'FAIL'},lambda s:{'status':'PASS' if s['limit']==0 else 'FAIL'})}
        self.b.add('a',{'suite':'python','input':2})
        self.b.add('b',{'suite':'node','input':2},100,['a'])
        self.b.add('c',{'suite':'json','input':'{"enabled":true,"limit":0}'},200,['b'])
        for id in ('a','b','c'):
            got,result=step(Backlog(self.path),routes)
            self.assertEqual((got,result['status']),(id,'PASS'))
        self.assertIsNone(step(self.b,routes))
    def test_failure_blocks(self):
        self.b.add('a',{'suite':'x','input':0})
        self.b.add('b',{'suite':'x','input':0},10,['a'])
        routes={'x':(lambda x:{},lambda s:{'status':'PASS'},lambda s:{'status':'FAIL'})}
        self.assertEqual(step(self.b,routes)[1]['status'],'FAIL')
        self.assertIsNone(step(self.b,routes))
    def test_atomic_claim(self):
        self.b.add('a',{})
        with ThreadPoolExecutor(max_workers=8) as pool:
            claims=list(pool.map(lambda _:self.b.claim(),range(16)))
        self.assertEqual(sum(x is not None for x in claims),1)
        id,_,token=next(x for x in claims if x)
        self.assertFalse(self.b.finish(id,'wrong',{'status':'PASS'}))
        self.assertIsNone(Backlog(self.path).claim())
        self.assertTrue(self.b.finish(id,token,{'status':'PASS'}))
    def test_unknown_dependency(self):
        with self.assertRaises(ValueError): self.b.add('a',{},deps=['missing'])
