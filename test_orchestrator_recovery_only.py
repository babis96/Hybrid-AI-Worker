"""Recovery-only construction must never start an empty worker."""
import tempfile
import threading
import unittest
from pathlib import Path

from orchestrator import Orchestrator


class RecoveryOnlyTests(unittest.TestCase):
    def test_empty_handlers_cannot_serve(self):
        with tempfile.TemporaryDirectory() as d:
            lock = Path(d) / "lock"
            worker = Orchestrator(None, {}, lock)
            with self.assertRaisesRegex(ValueError, "no handlers"):
                worker.serve(threading.Event())
            self.assertFalse(lock.exists())

    def test_unknown_handlers_are_rejected(self):
        with self.assertRaises(ValueError):
            Orchestrator(None, {"unknown": lambda *_: None}, "unused")


if __name__ == "__main__":
    unittest.main()
