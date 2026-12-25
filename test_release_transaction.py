import unittest,tempfile,sqlite3
from pathlib import Path
from contextlib import closing
from release_transaction import isolated_check,activate
class ReleaseTests(unittest.TestCase):
    def test_schema(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('ledger.db','service-backlog.db'):
                with closing(sqlite3.connect(root/name)) as c:
                    c.execute('CREATE TABLE t(x)'); c.commit()
            def mutate(copy):
                with closing(sqlite3.connect(copy/'ledger.db')) as c:
                    c.execute('ALTER TABLE t ADD COLUMN y'); c.commit()
            with self.assertRaises(ValueError): isolated_check(root,mutate)
            isolated_check(root,lambda p:None)
    def test_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); old=root/'old'; new=root/'new'; old.mkdir(); new.mkdir()
            pointer=root/'current'; pointer.symlink_to(old)
            events=[]
            with self.assertRaises(ValueError):
                activate(pointer,new,lambda:events.append('stop'),lambda:events.append('start'),lambda:pointer.resolve()==old)
            self.assertEqual(pointer.resolve(),old)
            self.assertEqual(events,['stop','start','stop','start'])
