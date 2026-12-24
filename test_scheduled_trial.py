import unittest,shutil
from scheduled_trial import TASK,execute
class ScheduledTrialTests(unittest.TestCase):
    def proposal(self,source):
        return dict({k:TASK[k] for k in ('task_id','nonce','revision','source_sha256')},replacement=source)
    @unittest.skipUnless(shutil.which('bwrap'),'sandbox unavailable')
    def test_real(self):
        r=execute(self.proposal(TASK['source'].replace(' > ',' >= ')))
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(r['baseline']['status'],'FAIL')
        self.assertEqual(execute(self.proposal(TASK['source']))['status'],'FAIL')
    def test_reject(self):
        with self.assertRaises(ValueError): execute(self.proposal('import os'))
