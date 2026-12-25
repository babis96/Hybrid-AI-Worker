import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from orchestrator_service import execute_api_task
class ReceiptFailure(unittest.TestCase):
    def test_receipt_write_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            task={'suite':'python-failure-class','files':['real_dispatch.py'],'commit':'a'*40}
            with patch('orchestrator_service.authorize'),patch('orchestrator_service.inventory',return_value={}),patch('orchestrator_service.private_read',return_value='fixture'),patch('orchestrator_service.execute',return_value={'status':'FAIL','reason':'proposal_failed'}),patch('orchestrator_service.write_checkpoint') as checkpoint:
                def persist(*args): raise OSError('SECRET')
                with self.assertRaisesRegex(RuntimeError,'^receipt_write_failed$'):
                    execute_api_task(p,{},'fixture',{},task,{'files':task['files']},p,None,persist)
                self.assertEqual(checkpoint.call_args.args[2:],('result_persistence','FAIL',{'reason':'receipt_write_failed'}))
