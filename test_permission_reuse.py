import unittest,copy
from permission_reuse import CASES,decision,proposal,probe
class ReuseTests(unittest.TestCase):
    def test_reuse(self):
        good=dict.fromkeys(CASES,True); bad=dict(good,post=False)
        self.assertEqual(decision(bad,good),'REUSE')
        self.assertEqual(decision(bad,bad),'REPAIR')
        self.assertEqual(decision(good,good),'REVIEW')
    def test_incomplete(self):
        self.assertEqual(decision({},{}),'REVIEW')
        self.assertEqual(decision(dict.fromkeys(CASES,1),dict.fromkeys(CASES,True)),'REVIEW')
    def test_evidence(self):
        r={'results':{'baseline':dict.fromkeys(CASES,False),'candidate':dict.fromkeys(CASES,True)},'decision':'REUSE'}
        self.assertFalse(proposal(r,copy.deepcopy(r))['executable'])
        other=copy.deepcopy(r); other['decision']='REPAIR'
        with self.assertRaises(ValueError): proposal(r,other)
    def test_actual_node(self):
        r=probe(b'export function evaluateAction(){return {allowed:true}}')
        self.assertTrue(r['valid'])
        self.assertFalse(r['post'])
        self.assertFalse(r['invalid-expiry'])
