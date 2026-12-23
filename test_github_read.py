import unittest,json,base64
from unittest.mock import patch,MagicMock
from github_read import fetch,NoRedirect
class ReadTests(unittest.TestCase):
    def test_scope(self):
        for repo,branch,path in [('evil?x/y','feature','package.json'),('a/b','main','package.json'),('a/b','feature','secret')]:
            with self.assertRaises(ValueError): fetch(repo,branch,path,'fake')
    def test_redirect(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,'',{},'https://example.org'))
    @patch('github_read.urllib.request.build_opener')
    def test_get(self,opener):
        response=opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value=json.dumps({'type':'file','encoding':'base64','size':2,'content':base64.b64encode(b'{}').decode()}).encode()
        self.assertEqual(fetch('a/b','feature','package.json','fake'),b'{}')
        req=opener.return_value.open.call_args.args[0]
        self.assertEqual(req.get_method(),'GET')
        self.assertEqual(req.full_url,'https://api.github.com/repos/a/b/contents/package.json?ref=feature')
    @patch('github_read.urllib.request.build_opener')
    def test_oversize(self,opener):
        opener.return_value.open.return_value.__enter__.return_value.read.return_value=b'x'*200001
        with self.assertRaises(ValueError): fetch('a/b','feature','package.json','fake')
