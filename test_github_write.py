import unittest,base64
from unittest.mock import patch
from github_write import GitHubWrite
class TransportTests(unittest.TestCase):
    def setUp(self):
        self.r=GitHubWrite('fixture', ['owner/repo'])
        self.p={'repository':'owner/repo','branch':'implementation/test','parent':'a'*40,'message':'fixture','files':{'a.txt':'hello'}}
    def test_scope(self):
        with self.assertRaises(ValueError): self.r.repo('other/repo')
        with self.assertRaises(ValueError): self.r.head('owner/repo','main')
    def test_mutation(self):
        with patch.object(self.r,'is_private',return_value=True),patch.object(self.r,'head',return_value='a'*40),patch.object(self.r,'query',return_value={'createCommitOnBranch':{'commit':{'oid':'b'*40}}}) as q:
            self.assertEqual(self.r.compare_and_swap(self.p),'b'*40)
            v=q.call_args.args[1]['input']
            self.assertEqual(v['expectedHeadOid'],'a'*40)
            self.assertEqual(v['fileChanges']['additions'],[{'path':'a.txt','contents':base64.b64encode(b'hello').decode()}])
    def test_conflict(self):
        with patch.object(self.r,'is_private',return_value=True),patch.object(self.r,'head',return_value='c'*40),patch.object(self.r,'query') as q:
            with self.assertRaises(ValueError): self.r.compare_and_swap(self.p)
            q.assert_not_called()
    def test_public(self):
        with patch.object(self.r,'is_private',return_value=False),patch.object(self.r,'query') as q:
            with self.assertRaises(ValueError): self.r.compare_and_swap(self.p)
            q.assert_not_called()
    def test_match(self):
        responses=[{'repository':{'object':{'messageHeadline':'fixture','parents':{'nodes':[{'oid':'a'*40}]}}}},{'repository':{'object':{'text':'hello','isTruncated':False}}}]
        with patch.object(self.r,'query',side_effect=responses):
            self.assertTrue(self.r.matches(self.p,'b'*40))
    def test_mismatch(self):
        with patch.object(self.r,'query',return_value={'repository':{'object':{'messageHeadline':'wrong','parents':{'nodes':[{'oid':'a'*40}]}}}}):
            self.assertFalse(self.r.matches(self.p,'b'*40))
