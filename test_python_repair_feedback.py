import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from real_dispatch import execute
from restricted_python_runner import cases
class PythonRepairFeedback(unittest.TestCase):
    def test_repeat_feedback(self):
        task=dict(task_id='fixture',nonce='fixture',revision=1,suite='python-failure-class',commit='a'*40,files=['real_dispatch.py'])
        edits=[dict(path='real_dispatch.py',before_sha256='a'*64,old='old',new='new')]
        histories=[]
        def propose(task,approval,root,db,provider,*args):
            provider('{}')
            return edits
        def provider(payload,history):
            histories.append(history)
        failure={'status':'FAIL','result':{'status':'FAIL','checks':{'15':{'status':'FAIL','exit_code':1,'executed':True}}}}
        with tempfile.TemporaryDirectory() as d, patch('real_dispatch.authorize'), patch('real_dispatch.inventory',return_value={}), patch('real_dispatch.propose',side_effect=propose), patch('real_dispatch.dispatch',return_value=failure) as dispatch:
            result=execute(task,{'files':task['files']},Path(d),Path(d)/'ledger.db',provider,None)
        self.assertEqual(dispatch.call_count,1)
        self.assertEqual(len(histories),2)
        self.assertEqual(histories[1][0]['previous_edits'],edits)
        self.assertEqual(histories[1][0]['failed_cases'],[dict(case=15,input=cases()[14][0],expected=cases()[14][1])])
        self.assertEqual(result['reason'],'repeated patch')
        self.assertEqual(len(result['attempts']),2)
