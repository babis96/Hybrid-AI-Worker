import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from backlog import Backlog

class WalContract(unittest.TestCase):
    def test_wal_enabled(self):
        with tempfile.TemporaryDirectory() as d:
            q = Backlog(Path(d) / "queue.db")
            with closing(q.connect()) as db:
                self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                self.assertEqual(db.execute("PRAGMA synchronous").fetchone()[0], 2)
