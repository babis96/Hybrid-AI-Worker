import unittest
from unittest.mock import Mock
from google_docs_adapter import DocsStore
class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.api=Mock()
        self.store=DocsStore(self.api,{'pending':'p','inbox':'i','log':'l'})
        self.read=self.api.documents.return_value.get.return_value.execute
        self.write=self.api.documents.return_value.batchUpdate
    def doc(self,s,rev='r1'):
        return {'revisionId':rev,'body':{'content':[{'paragraph':{'elements':[{'textRun':{'content':s}}]}}]}}
    def test_revision(self):
        self.read.side_effect=[self.doc('\n'),self.doc('\nMARK value\n','r2')]
        self.store.ensure_line('inbox','MARK','MARK value')
        self.assertEqual(self.write.call_args.kwargs['body']['writeControl'],{'requiredRevisionId':'r1'})
    def test_duplicate(self):
        self.read.return_value=self.doc('MARK value\n')
        self.store.ensure_line('inbox','MARK','MARK value')
        self.write.assert_not_called()
    def test_conflict(self):
        self.read.return_value=self.doc('MARK other\n')
        with self.assertRaises(ValueError): self.store.ensure_line('inbox','MARK','MARK value')
        self.write.assert_not_called()
    def test_pending_changed(self):
        self.read.return_value=self.doc('new\n')
        with self.assertRaises(ValueError): self.store.clear_if_equal('old')
        self.write.assert_not_called()
    def test_utf16_clear(self):
        self.read.return_value=self.doc('😀\n')
        self.store.clear_if_equal('😀')
        self.assertEqual(self.write.call_args.kwargs['body']['requests'][0]['deleteContentRange']['range']['endIndex'],3)
    def test_revision_failure(self):
        self.read.return_value=self.doc('\n')
        self.write.return_value.execute.side_effect=RuntimeError('revision conflict')
        with self.assertRaises(RuntimeError): self.store.ensure_line('log','MARK','MARK value')
