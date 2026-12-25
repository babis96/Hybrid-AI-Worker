import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from master_scheduled_adapter import adapt
from scheduled_cp_approval import provision
from qa_eligibility import digest
from scheduled_service_cycle import cycle
from parallel_backlog import ParallelBacklog
from orchestrator import Orchestrator
from test_scheduled_doc import Store
from oauth_transport import private_write

class MasterDocsTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); a=p/'approvals'; a.mkdir(mode=0o700)
            rows=[]
            for id,deps in [('one',[]),('two',['one'])]:
                t=dict(task_id=id,nonce=id,revision=1,repository='babis96/QA-Workstation-',branch='test',commit='a'*40,files=['x'],suite='node-privacy',objective='fix')
                approval={k:t[k] for k in ('repository','branch','commit','files','suite')}
                approval.update(task_sha256=digest(t),disclosure=True,delivery=False)
                row=dict(task=t,approval=approval,lane='scheduled',priority=0,dependencies=deps)
                cp=dict(lane='scheduled',repository=t['repository'],files=['x'],cp=dict(id=id,path='x',test='test',objective='fix'),commit=t['commit'],root=d,priority=0,dependencies=deps)
                provision(a,cp,'APPROVE '+digest(cp))
                rows.append((id,adapt(row,p,a,'test')))
            q=ParallelBacklog(p/'queue.db'); s=Store()
            with patch('scheduled_doc.inventory',return_value={'x':b'old','test':b'tests'}):
                self.assertEqual(cycle(s,p,q,rows),'WAITING')
                arm=json.loads((p/'scheduled-doc-arm.json').read_text())
                private_write(p/'one.scheduled-receipt.txt','CP003_PROPOSAL:'+json.dumps([dict(path='x',before_sha256=arm['digest'],nonce=arm['nonce'],replacement='new')]))
                self.assertEqual(cycle(s,p,q,rows),'ADMITTED')
                o=Orchestrator(q,{'scheduled':lambda id,row:{'status':'PASS'}},p/'lock')
                self.assertTrue(o.tick('scheduled'))
                self.assertEqual(cycle(s,p,q,rows),'FINALIZED')
                self.assertEqual(cycle(s,p,q,rows),'WAITING')
                self.assertEqual(json.loads(s.raw)['task_id'],'two')
