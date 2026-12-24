import unittest,tempfile,subprocess,sys,time
from pathlib import Path
from backlog import Backlog
from bounded_loop import run
class ParentCrash(unittest.TestCase):
    def test_parent_death(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); b=Backlog(root/'db'); b.add('a',{'suite':'x','input':1})
            code="""import sys,time
from pathlib import Path
from backlog import Backlog
from bounded_loop import run
root=Path(sys.argv[1])
def prepare(x):
    (root/'started').touch()
    time.sleep(3)
    (root/'escaped').touch()
    return {}
ok=lambda s:{'status':'PASS'}
run(Backlog(root/'db'),{'x':(prepare,ok,ok)})
"""
            with subprocess.Popen([sys.executable,'-c',code,d]) as p:
                try:
                    deadline=time.monotonic()+10
                    while not (root/'started').exists() and time.monotonic()<deadline: time.sleep(.02)
                    self.assertTrue((root/'started').exists())
                    p.kill(); p.wait(timeout=5)
                finally:
                    if p.poll() is None: p.kill()
            time.sleep(3.2)
            self.assertFalse((root/'escaped').exists())
            r=run(b,{})
            self.assertEqual(r['recovered'],['a'])
            self.assertEqual(r['reason'],'IDLE')
