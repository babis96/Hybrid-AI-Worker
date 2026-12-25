import unittest,tempfile,sqlite3,json
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from real_dispatch import execute
class AttemptExceptions(unittest.TestCase):
    def test_failures(self):
        for error,stage,reason in [(RuntimeError('SECRET'),'proposal','proposal_failed'),(ValueError('budget'),'proposal','quota_rejected'),(ValueError('SECRET'),'evaluation','evaluation_failed')]:
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as d:
                db=Path(d)/'ledger.db'
                task=dict(task_id='fixture',nonce='fixture',revision=1,suite='python-failure-class',commit='a'*40,files=['real_dispatch.py'])
                with patch('real_dispatch.authorize'),patch('real_dispatch.inventory',return_value={}),patch('real_dispatch.propose',side_effect=error if stage=='proposal' else None,return_value=[{}]) as propose,patch('real_dispatch.dispatch',side_effect=error):
                    result=execute(task,{'files':task['files']},Path(d),db,None,None)
                self.assertEqual(result['reason'],reason)
                self.assertEqual(propose.call_count,1)
                with closing(sqlite3.connect(db)) as c:
                    rows=c.execute('SELECT state,evidence FROM live_attempts').fetchall()
                self.assertEqual(len(rows),1)
                self.assertEqual(rows[0][0],'FINISHED')
                self.assertEqual(json.loads(rows[0][1])['reason'],reason)
                self.assertNotIn('SECRET',json.dumps(result))
