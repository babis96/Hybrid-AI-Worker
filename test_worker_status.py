import unittest, tempfile, sqlite3, json
from pathlib import Path
from unittest.mock import Mock
from backlog import Backlog
from worker_status import snapshot, publish, REPO, BRANCH
from shared_budget import reserve

class StatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.q = Backlog(self.root/'backlog.db')
        self.db = self.root/'ledger.db'

    def test_quota_and_active(self):
        self.q.add('task-1', {'lane':'free-api','secret':'never publish'})
        self.q.claim()
        self.assertTrue(reserve(self.db,'call-1',daily_limit=6))
        s = snapshot(self.q,self.db,6)
        self.assertEqual(s['quota'], {'used':1,'limit':6,'remaining':5})
        self.assertEqual(s['backlog']['RUNNING'],1)
        self.assertEqual(s['active'][0]['id'],'task-1')
        self.assertNotIn('secret',json.dumps(s))

    def test_missing_ledger(self):
        self.assertIsNone(snapshot(self.q,self.db,6)['quota']['used'])

    def test_invalid_limit(self):
        for limit in (0,451,True,'6'):
            with self.assertRaises(ValueError): snapshot(self.q,self.db,limit)

    def test_private_guard(self):
        remote = Mock()
        remote.is_private.return_value = False
        with self.assertRaises(ValueError): publish(remote,{})
        remote.compare_and_swap.assert_not_called()

    def test_publish_scope(self):
        remote = Mock()
        remote.is_private.return_value = True
        remote.head.return_value = 'a'*40
        publish(remote,{'schema':1})
        plan = remote.compare_and_swap.call_args.args[0]
        self.assertEqual((plan['repository'],plan['branch']),(REPO,BRANCH))
        self.assertEqual(set(plan['files']),{'WORKER_STATUS.json'})

if __name__ == '__main__': unittest.main()
