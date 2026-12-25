import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from scheduled_cp_approval import provision,authorize
from qa_eligibility import digest
from scheduled_doc import publish,finalize
from scheduled_service_cycle import cycle
from parallel_backlog import ParallelBacklog
from test_scheduled_doc import Store

class ScopeTests(unittest.TestCase):
    def row(self,d):
        return {'lane':'scheduled','repository':'babis96/QA-Workstation-','files':['x'],'root':d,'commit':'a'*40,'cp':{'id':'one','path':'x','test':'test','objective':'fix'}}
    def test_approval(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); row=self.row(d)
            with self.assertRaises(ValueError): provision(p,row,'wrong')
            provision(p,row,'APPROVE '+digest(row))
            self.assertEqual(authorize(p,row),row)
            with self.assertRaises(ValueError): authorize(p,{**row,'commit':'b'*40})
    def test_payload_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); s=Store(); row=self.row(d)
            with patch('scheduled_doc.inventory',return_value={'x':b'old','test':b'tests'}):
                publish(s,p,row)
                with self.assertRaises(ValueError): publish(s,p,{**row,'commit':'b'*40})
                s.raw=s.raw.replace('fix','tampered')
                with self.assertRaises(ValueError): finalize(s,p,row,{'status':'PASS'})
                self.assertTrue(s.raw)
    def test_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); s=Store(); q=ParallelBacklog(p/'queue.db')
            row={**self.row(d),'dependencies':['QBE-001']}
            self.assertEqual(cycle(s,p,q,[('one',row)]),'IDLE')
            self.assertIsNone(s.pending())
