import unittest,shutil
from cp_runner import evaluate
@unittest.skipUnless(shutil.which('bwrap') and shutil.which('node'),'local sandbox required')
class CPTests(unittest.TestCase):
    def test_real_node(self):
        tests=b"""import test from 'node:test';import assert from 'node:assert/strict';import {f} from './subject.mjs';for(let i=0;i<3;i++)test('case '+i,()=>assert.equal(f(i),i+1));"""
        r=evaluate(b'export const f=x=>x;',b'export const f=x=>x+1;',tests,'subject.mjs','subject.test.mjs')
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(r['candidate']['executed'],3)
