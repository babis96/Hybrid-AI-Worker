import unittest
from unittest.mock import patch
from project_sync import read_pinned

class SyncTests(unittest.TestCase):
    @patch('project_sync.subprocess.check_output')
    def test_denied(self,run):
        for repo,ref,path in [('foreign/repo','a'*40,'WORKER_TASKS.json'),('babis96/QA-Workstation-','main','WORKER_TASKS.json'),('babis96/QA-Workstation-','a'*40,'secret')]:
            with self.assertRaises(ValueError): read_pinned(repo,ref,path)
        run.assert_not_called()
    @patch('project_sync.subprocess.check_output')
    def test_pin_mismatch(self,run):
        run.side_effect=[b'',b'',b'b'*40]
        with self.assertRaises(ValueError): read_pinned('babis96/QA-Workstation-','a'*40,'WORKER_TASKS.json')
    @patch('project_sync.subprocess.check_output')
    def test_read(self,run):
        run.side_effect=[b'',b'',b'a'*40,b'2',b'{}']
        self.assertEqual(read_pinned('babis96/QA-Workstation-','a'*40,'WORKER_TASKS.json'),'{}')
        self.assertTrue(all(c.kwargs['timeout']==30 for c in run.call_args_list))
        self.assertFalse(any('push' in c.args[0] or 'checkout' in c.args[0] for c in run.call_args_list))
