import unittest,tempfile,json
from pathlib import Path
import test_github_proposal as fixtures
from test_docs_cycle import Store
from proposal_delivery import deliver
class DeliveryTests(unittest.TestCase):
    def test_recovery(self):
        fixture=fixtures.ProposalTests(); fixture.setUp()
        store=Store(json.dumps(fixture.task)); store.fail=True
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'db'
            with self.assertRaises(OSError): deliver(store,db,lambda *a:fixture.raw,fixture.allowed)
            store.fail=False
            r=deliver(store,db,lambda *a:self.fail('unexpected fetch'),fixture.allowed)
            self.assertEqual(r['status'],'PROPOSED')
            self.assertEqual(len(store.lines),2)
            self.assertIsNone(store.raw)
    def test_idle(self):
        self.assertEqual(deliver(Store(None),None,None,None),{'status':'IDLE'})
