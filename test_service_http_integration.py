import unittest,tempfile,json,hashlib,subprocess,io
from pathlib import Path
from unittest.mock import patch
from orchestrator_service import execute_api_task,current_quota_used,persist_service_result
from host_regression import PATH
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator

class ServiceHTTPIntegration(unittest.TestCase):
    def test_two_approved_tasks(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); root=p/'repo'; root.mkdir()
            def git(*args): return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL)
            git('init','-q')
            f=root/PATH; f.parent.mkdir(parents=True)
            old='export function evaluateAction(){return {allowed:true}}'
            good="export function evaluateAction(p,a){return {allowed:p.status==='ACTIVE' && Date.parse(p.expiresAt)>1700000000000 && p.allowedOrigins.includes(new URL(a.url).origin) && a.method==='GET'}}"
            f.write_text(old); git('add','.'); git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture')
            commit=git('rev-parse','HEAD').decode().strip()
            key=p/'gemini.key'; key.write_text('fixture-key'); key.chmod(0o600)
            cfg={'daily_limit':3,'free_only':True,'billing_disabled_confirmed':True}
            q=ParallelBacklog(p/'queue.db')
            for i in (1,2):
                task=dict(task_id='T'+str(i),nonce='N'+str(i),revision=1,repository='fixture/repo',branch='test',commit=commit,files=[PATH],suite='node-permission',objective='fix permission')
                approval={k:task[k] for k in ('repository','branch','commit','files','suite')}
                approval.update(disclosure=True,task_sha256=hashlib.sha256(json.dumps(task,sort_keys=True,separators=(',',':')).encode()).hexdigest())
                q.add_task(task['task_id'],dict(task=task,approval=approval,lane='free-api',priority=3-i,dependencies=[] if i==1 else ['T1'],repository=task['repository'],files=task['files']))
            calls=[]
            def http(req,timeout):
                calls.append(req.full_url)
                new=old.replace('true','false') if len(calls)==1 else good
                edits=[dict(path=PATH,before_sha256=hashlib.sha256(old.encode()).hexdigest(),old=old,new=new)]
                return io.BytesIO(json.dumps({'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps(edits)}]}}]}).encode())
            def persist(id,row,result):
                persist_service_result(p,q,id,row,result)
            def handler(id,row):
                return execute_api_task(p,cfg,id,row,row['task'],row['approval'],root,lambda _:self.fail('unexpected fallback'),persist)
            orch=Orchestrator(q,{'free-api':handler},p/'lock')
            with patch('generic_gemini.urllib.request.build_opener') as opener:
                opener.return_value.open.side_effect=http
                self.assertTrue(orch.tick('free-api'))
                self.assertTrue(orch.tick('free-api'))
                self.assertFalse(orch.tick('free-api'))
            self.assertEqual(len(calls),3)
            self.assertEqual(current_quota_used(p/'ledger.db'),3)
            for id in ('T1','T2'):
                envelope=json.loads((p/(id+'.service-result.json')).read_text())
                self.assertTrue(envelope['token'])
                self.assertEqual(len(envelope['task_digest']),64)
                self.assertEqual((p/(id+'.service-result.json')).stat().st_mode & 0o777,0o600)
                receipt=envelope['result']
                self.assertEqual(receipt['status'],'PASS',receipt)
                self.assertEqual(receipt['regression']['status'],'PASS')
            self.assertEqual(len(q.completed()),2)
