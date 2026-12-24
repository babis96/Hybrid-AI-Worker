import unittest,json,tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
from scheduled_inbox import collect,archive_pending
from scheduled_doc import publish
from test_scheduled_doc import Store
class InboxStore(Store):
    inbox=''
    def read(self,c):
        if c=='inbox': return self.inbox,'rev'
        return super().read(c)
class InboxTests(unittest.TestCase):
    def test_receive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); s=InboxStore()
            row={'root':d,'commit':'fixture','cp':{'id':'one','path':'x','test':'test','objective':'fix'}}
            with patch('scheduled_doc.inventory',return_value={'x':b'old','test':b'tests'}):
                a=publish(s,p,row)
            e={'path':'x','before_sha256':a['digest'],'nonce':a['nonce'],'replacement':'new'}
            s.inbox='CP003_PROPOSAL:'+json.dumps([{**e,'nonce':'wrong'}])
            self.assertIsNone(collect(s,p,row,a))
            s.inbox='CP003_PROPOSAL:'+json.dumps([e])
            self.assertTrue(collect(s,p,row,a).exists())
            s.inbox+='\nCP003_PROPOSAL:'+json.dumps([{**e,'replacement':'other'}])
            with self.assertRaises(ValueError): collect(s,p,row,a)
    def test_archive(self):
        s=InboxStore(); s.raw=json.dumps({'task_id':'CP003-01'})
        digest=hashlib.sha256(s.raw.encode()).hexdigest()
        with self.assertRaises(ValueError): archive_pending(s,'wrong')
        self.assertTrue(archive_pending(s,digest))
        self.assertIsNone(s.pending())
        self.assertIn('HW_ARCHIVE:'+digest,s.lines)
        self.assertFalse(archive_pending(s,digest))
