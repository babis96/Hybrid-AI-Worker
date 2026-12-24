import unittest
from delivery_transaction import deliver
class Remote:
    def __init__(self): self.current='base'; self.calls=0
    def is_private(self,r): return True
    def head(self,r,b): return self.current
    def matches(self,p,c): return c=='candidate' and self.calls==1
    def compare_and_swap(self,p):
        if self.current!=p['parent']: raise ValueError('conflict')
        self.calls+=1; self.current='candidate'; return self.current
class DeliveryTests(unittest.TestCase):
    def test_replay(self):
        r=Remote(); p={'repository':'fixture','branch':'implementation/test','parent':'base'}
        self.assertFalse(deliver(p,r)['replayed'])
        self.assertTrue(deliver(p,r)['replayed'])
        self.assertEqual(r.calls,1)
    def test_conflict(self):
        r=Remote(); r.current='other'
        with self.assertRaises(ValueError): deliver({'repository':'fixture','branch':'implementation/test','parent':'base'},r)
        self.assertEqual(r.calls,0)
