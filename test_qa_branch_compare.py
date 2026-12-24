import unittest,copy
from qa_branch_compare import compare,verify,envelopes,tree

class CompareTests(unittest.TestCase):
    pins=dict(zip(('integration','competitive','business','continuous'),('a'*40,'b'*40,'c'*40,'d'*40)))
    def reader(self,url):
        if '/commits/' in url:
            pin=url.rsplit('/',1)[1]
            return {'sha':pin,'tree':{'sha':pin}}
        pin=url.rsplit('/',1)[1].split('?')[0]
        return {'sha':pin,'truncated':False,'tree':[{'type':'blob','path':'shared','sha':'e'*40},{'type':'blob','path':'changed','sha':pin}]}
    def test_comparison(self):
        r=compare(self.pins,self.reader)
        self.assertEqual(len(r['pairs']),6)
        for p in r['pairs'].values():
            self.assertEqual(p['same'],['shared'])
            self.assertEqual(p['changed'],['changed'])
        c=verify(r,self.pins,self.reader)
        self.assertFalse(envelopes(r,c)[0]['executable'])
    def test_tampering(self):
        r=compare(self.pins,self.reader); c=verify(r,self.pins,self.reader)
        r['parent_certified']=True
        with self.assertRaises(ValueError): verify(r,self.pins,self.reader)
        with self.assertRaises(ValueError): envelopes(r,c)
    def test_truncated(self):
        def reader(url):
            r=self.reader(url)
            if 'truncated' in r: r['truncated']=True
            return r
        with self.assertRaises(ValueError): tree('a'*40,reader)
    def test_unpinned(self):
        with self.assertRaises(ValueError): tree('main',self.reader)
