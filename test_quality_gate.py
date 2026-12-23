import unittest,subprocess,tempfile,sys,shutil,json
from pathlib import Path
from quality_gate import evaluate
class QualityTests(unittest.TestCase):
    def check(self,source,command,assertion):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'subject'; p.write_bytes(source)
            r=subprocess.run(command+[str(p),assertion],capture_output=True,timeout=5)
            return {'status':'PASS' if r.returncode==0 else 'FAIL'}
    def test_python(self):
        cmd=[sys.executable,'-I','-c','import sys; ns={}; exec(open(sys.argv[1]).read(),ns); assert eval(sys.argv[2],ns)']
        run=lambda s,a:self.check(s['x'],cmd,a)
        self.assertEqual(evaluate({'x':b'def f(x): return abs(x)'},lambda s:run(s,'f(2)==2'),lambda s:run(s,'f(-2)==-2'))['status'],'FAIL')
        self.assertEqual(evaluate({'x':b'def f(x): return x'},lambda s:run(s,'f(2)==2'),lambda s:run(s,'f(-2)==-2'))['status'],'PASS')
    def test_node(self):
        node=shutil.which('node')
        if not node: self.skipTest('node unavailable')
        cmd=[node,'-e','const f=eval(require("fs").readFileSync(process.argv[1],"utf8")); if(!eval(process.argv[2]))process.exit(1)']
        run=lambda s,a:self.check(s['x'],cmd,a)
        self.assertEqual(evaluate({'x':b'x=>Math.abs(x)'},lambda s:run(s,'f(2)===2'),lambda s:run(s,'f(-2)===-2'))['status'],'FAIL')
        self.assertEqual(evaluate({'x':b'x=>x'},lambda s:run(s,'f(2)===2'),lambda s:run(s,'f(-2)===-2'))['status'],'PASS')
    def test_json(self):
        def check(s,key,value):
            return {'status':'PASS' if json.loads(s['x'])[key]==value else 'FAIL'}
        a=lambda s:check(s,'enabled',True)
        b=lambda s:check(s,'limit',0)
        self.assertEqual(evaluate({'x':b'{"enabled":true,"limit":1}'},a,b)['status'],'FAIL')
        self.assertEqual(evaluate({'x':b'{"enabled":true,"limit":0}'},a,b)['status'],'PASS')
    def test_invalid_result(self):
        with self.assertRaises(ValueError): evaluate({},lambda s:{'status':'UNKNOWN'},lambda s:{'status':'PASS'})
