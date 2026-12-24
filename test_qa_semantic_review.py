import unittest,hashlib,base64
from qa_semantic_review import review,verify,proposals,source
class SemanticTests(unittest.TestCase):
    pins=dict(zip(('integration','competitive','business','continuous'),('a'*40,'b'*40,'c'*40,'d'*40)))
    def reader(self,url):
        raw=b'export function demo() {}' if url.endswith('a'*40) else b'export function demo() {return 1}'
        return {'content':base64.b64encode(raw).decode(),'sha':hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()}
    def test_divergence(self):
        r=review(self.pins,['demo.mjs'],self.reader)
        self.assertEqual(r['modules']['demo.mjs']['classification'],'review_required')
        c=verify(r,self.pins,['demo.mjs'],self.reader)
        self.assertFalse(proposals(r,c)[0]['executable'])
    def test_tamper(self):
        r=review(self.pins,['demo.mjs'],self.reader)
        c=verify(r,self.pins,['demo.mjs'],self.reader)
        r['parent_certified']=True
        with self.assertRaises(ValueError): verify(r,self.pins,['demo.mjs'],self.reader)
        with self.assertRaises(ValueError): proposals(r,c)
    def test_blob(self):
        with self.assertRaises(ValueError): source('a'*40,'demo.mjs',lambda _: {'content':'YQ==','sha':'b'*40})
    def test_path(self):
        with self.assertRaises(ValueError): review(self.pins,['../demo.mjs'],self.reader)
