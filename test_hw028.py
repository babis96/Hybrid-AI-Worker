import unittest,tempfile,json,sqlite3,subprocess,sys,time
from pathlib import Path
from contextlib import closing
from backlog import Backlog
from backlog_bridge import ingest,deliver_completed
from bounded_loop import run
from task_router import step
class Store:
    def __init__(self,raw): self.raw=raw; self.lines={}; self.clear_fail=True; self.log_fail=True
    def pending(self): return self.raw
    def clear_if_equal(self,raw):
        if self.clear_fail: raise OSError('clear')
        if self.raw!=raw: raise ValueError('conflict')
        self.raw=None
    def ensure_line(self,channel,marker,line):
        if channel=='log' and self.log_fail: raise OSError('log')
        key=(channel,marker)
        if key in self.lines and self.lines[key]!=line: raise ValueError('conflict')
        self.lines[key]=line
class HW028(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.root=Path(d.name); self.b=Backlog(self.root/'db')
    def test_delivery_recovery(self):
        raw=json.dumps({'id':'a','scope':'synthetic-backlog','suite':'x','input':1,'priority':0,'deps':[]})
        store=Store(raw); calls=[]
        ok=lambda s:{'status':'PASS'}
        routes={'x':(lambda x:(calls.append(x) or {}),ok,ok)}
        with self.assertRaises(OSError): ingest(self.b,store,routes)
        store.clear_fail=False
        self.assertEqual(ingest(Backlog(self.b.path),store,routes),'a')
        self.assertEqual(step(self.b,routes)[1]['status'],'PASS')
        with closing(sqlite3.connect(self.b.path)) as c:
            self.assertEqual({r[0] for r in c.execute('SELECT stage FROM stages')},{'PREPARED','ACCEPTANCE','ADVERSARIAL'})
        with self.assertRaises(OSError): deliver_completed(self.b,store)
        store.log_fail=False
        self.assertEqual(deliver_completed(Backlog(self.b.path),store),['a'])
        self.assertEqual(len(store.lines),2)
        self.assertIsNone(step(self.b,routes)); self.assertEqual(calls,[1])
    def test_descendant_timeout(self):
        self.b.add('a',{'suite':'x','input':1})
        marker=self.root/'escaped'
        def prepare(x):
            child=subprocess.Popen([sys.executable,'-c','import time,pathlib,sys; time.sleep(2); pathlib.Path(sys.argv[1]).touch()',str(marker)])
            child.wait(timeout=10)
            time.sleep(10)
            return {}
        ok=lambda s:{'status':'PASS'}
        self.assertEqual(run(self.b,{'x':(prepare,ok,ok)},max_seconds=1)['reason'],'TIMEOUT')
        time.sleep(2)
        self.assertFalse(marker.exists())
    def test_identity_conflict(self):
        self.b.add('a',{'x':1})
        self.b.add('a',{'x':1})
        with self.assertRaises(ValueError): self.b.add('a',{'x':2})
