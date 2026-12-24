import json, tempfile, subprocess, sys, unittest
from pathlib import Path
class LocalBridgeTests(unittest.TestCase):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'input.json').write_text(json.dumps({'scope':'synthetic','task':{'task_id':'T','nonce':'N','revision':1,'allowed_keys':['value']},'document':{},'patch':[{'op':'add','key':'value','value':42}]}))
            def run(name):
                subprocess.run([sys.executable,str(Path(__file__).with_name('local_bridge.py')),'--input',str(p/'input.json'),'--output',str(p/name),'--ledger',str(p/'db')],check=True,timeout=10)
                return json.loads((p/name).read_text())
            self.assertEqual(run('first.json')['outcome']['document'],{'value':42})
            self.assertEqual(run('second.json')['outcome']['status'],'BLOCKED')
