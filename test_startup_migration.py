import sqlite3,tempfile,unittest
from pathlib import Path
from contextlib import closing
from release_transaction import isolated_check
from live_attempt_gate import Attempts
from ledger import Ledger
class StartupMigration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        for name in ('ledger.db','service-backlog.db'):
            with closing(sqlite3.connect(self.root/name)) as c,c:
                c.execute('CREATE TABLE fixture(x INTEGER)'); c.execute('INSERT INTO fixture VALUES (7)')
    def probe(self,sql):
        def run(root):
            with closing(sqlite3.connect(root/'ledger.db')) as c,c: c.execute(sql)
        return run
    def test_known(self):
        isolated_check(self.root,lambda p:Attempts(p/'ledger.db'),allow_startup_additions=True)
        with closing(sqlite3.connect(self.root/'ledger.db')) as c:
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='live_attempts'").fetchone())
    def test_unknown(self):
        with self.assertRaises(ValueError): isolated_check(self.root,self.probe('CREATE TABLE unexpected(x)'),allow_startup_additions=True)
    def test_alter(self):
        with self.assertRaises(ValueError): isolated_check(self.root,self.probe('ALTER TABLE fixture ADD COLUMN y'),allow_startup_additions=True)
    def test_data(self):
        with self.assertRaises(ValueError): isolated_check(self.root,self.probe('UPDATE fixture SET x=8'),allow_startup_additions=True)
    def test_strict_default(self):
        with self.assertRaises(ValueError): isolated_check(self.root,lambda p:Attempts(p/'ledger.db'))
