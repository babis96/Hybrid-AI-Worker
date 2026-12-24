import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from scheduled_doc import publish,receive,finalize
class Store:
    def __init__(self): self.raw=''; self.lines={}
    def read(self,c): return self.raw+'\n','rev'
    def pending(self): return self.raw or None
    def write(self,c,rev,requests): self.raw=requests[0]['insertText']['text']
    def ensure_line(self,c,m,l): self.lines[m]=l
    def clear_if_equal(self,raw):
        assert self.raw==raw
        self.raw=''
class CycleTest(unittest.TestCase):
    def test_two_cycles(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); s=Store()
            with patch('scheduled_doc.inventory',return_value={'x':b'old','test':b'tests'}):
                for id in ['one','two']:
                    row={'root':d,'commit':'fixture','cp':{'id':id,'path':'x','test':'test','objective':'fix'}}
                    a=publish(s,p,row)
                    self.assertEqual(a,publish(s,p,row))
                    e={'path':'x','before_sha256':a['digest'],'nonce':a['nonce'],'replacement':'new'}
                    with self.assertRaises(ValueError): receive(p,row,'CP003_PROPOSAL:'+json.dumps([{**e,'nonce':'wrong'}]))
                    raw='CP003_PROPOSAL:'+json.dumps([e])
                    self.assertEqual(receive(p,row,raw),receive(p,row,raw))
                    finalize(s,p,row,{'status':'PASS'})
                    self.assertIsNone(s.pending())
                    self.assertFalse((p/'scheduled-doc-arm.json').exists())
                self.assertEqual(len(s.lines),2)
if __name__=='__main__': unittest.main()
