import tempfile,unittest,sqlite3
from pathlib import Path
from contextlib import closing
from restricted_first_task import plan
from restricted_api import admit
from approved_scope import authorize
from backlog_feeder import feed_approved
from parallel_backlog import ParallelBacklog
from release_transaction import upgrade
class RestrictedDeployment(unittest.TestCase):
    def test_first_task(self):
        with tempfile.TemporaryDirectory() as td:
            q=ParallelBacklog(Path(td)/'queue.db')
            row=plan()
            self.assertEqual(row['task']['nonce'],'HW-PROD-003-V1')
            self.assertEqual(row['task']['commit'],'6f2c908afb9801bf97a327b93d3eb25e462fe884')
            def check(id,row):
                admit(row); authorize(row['task'],row['approval'])
            self.assertEqual(feed_approved(q,[row],check,lambda *_:True),['HW-PROD-003'])
            self.assertEqual(q.claim_lane('free-api')[0],'HW-PROD-003')
    def test_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            old=root/'old'; old.mkdir()
            new=root/'new'; new.mkdir()
            pointer=root/'current'; pointer.symlink_to(old)
            for name in ('ledger.db','service-backlog.db'):
                with closing(sqlite3.connect(root/name)) as c:
                    c.execute('CREATE TABLE fixture (x)'); c.execute('INSERT INTO fixture VALUES (1)'); c.commit()
            events=[]
            with self.assertRaises(ValueError):
                upgrade(pointer,new,root,lambda _:None,lambda:events.append('stop'),lambda:events.append(pointer.resolve().name),lambda:pointer.resolve()==old)
            self.assertEqual(pointer.resolve(),old)
            self.assertEqual(events,['stop','new','stop','old'])
            for name in ('ledger.db','service-backlog.db'):
                with closing(sqlite3.connect(root/name)) as c: self.assertEqual(c.execute('SELECT x FROM fixture').fetchall(),[(1,)])
