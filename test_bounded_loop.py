import unittest,tempfile,os,time
from pathlib import Path
from backlog import Backlog
from bounded_loop import run
class LoopTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.root=Path(d.name); self.b=Backlog(self.root/'db')
    def add(self,id,suite='ok',deps=()):
        self.b.add(id,{'suite':suite,'input':id},deps=deps)
    def routes(self):
        def prepare(x):
            with open(self.root/'calls','a') as f: f.write(x+'\n')
            return {}
        def crash(x):
            prepare(x); os._exit(17)
        def slow(x):
            prepare(x); time.sleep(10); return {}
        ok=lambda s:{'status':'PASS'}
        return {'ok':(prepare,ok,ok),'crash':(crash,ok,ok),'slow':(slow,ok,ok)}
    def test_completed_not_replayed(self):
        self.add('a'); self.add('b',deps=['a'])
        self.assertEqual(run(self.b,self.routes(),1)['reason'],'BOUND')
        self.assertEqual(run(Backlog(self.b.path),self.routes())['reason'],'IDLE')
        self.assertEqual((self.root/'calls').read_text().splitlines(),['a','b'])
    def test_crash(self):
        self.add('a','crash'); self.add('b',deps=['a'])
        self.assertEqual(run(self.b,self.routes())['reason'],'CRASH')
        self.assertEqual(run(Backlog(self.b.path),self.routes())['reason'],'IDLE')
        self.assertEqual((self.root/'calls').read_text().splitlines(),['a'])
    def test_timeout(self):
        self.add('a','slow')
        self.assertEqual(run(self.b,self.routes(),max_seconds=1)['reason'],'TIMEOUT')
        self.assertEqual(run(self.b,self.routes())['reason'],'IDLE')
        self.assertEqual((self.root/'calls').read_text().splitlines(),['a'])
    def test_recovery(self):
        self.add('a'); self.b.claim()
        r=run(Backlog(self.b.path),self.routes())
        self.assertEqual(r['recovered'],['a'])
        self.assertFalse((self.root/'calls').exists())
