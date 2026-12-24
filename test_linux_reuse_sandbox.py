import unittest,json
from unittest.mock import patch
from linux_reuse_sandbox import run
class SandboxTests(unittest.TestCase):
    def test_missing(self):
        with patch('linux_reuse_sandbox.shutil.which',return_value=None):
            with self.assertRaises(ValueError): run(b'')
    def test_live(self):
        harness=b"""
import fs from 'node:fs';
import cp from 'node:child_process';
const denied=fn=>{try{fn();return false}catch{return true}};
console.log(JSON.stringify({home:denied(()=>fs.readFileSync('/etc/passwd')),write:denied(()=>fs.writeFileSync('/work/x','x')),spawn:denied(()=>cp.execFileSync('/bin/sh',['-c','true'])),credentials:!Object.keys(process.env).some(k=>/TOKEN|KEY|SECRET/i.test(k))}));
"""
        try: result=run(b'',harness)
        except (ValueError,OSError) as exc:
            self.skipTest('live sandbox unavailable: '+str(exc))
        self.assertEqual(result,dict(home=True,write=True,spawn=True,credentials=True))
