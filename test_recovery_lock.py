import fcntl,tempfile,threading,unittest
from pathlib import Path
from orchestrator import Orchestrator
from parallel_backlog import ParallelBacklog

class RecoveryLockTests(unittest.TestCase):
    def test_startup_and_cycle_locked(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); stop=threading.Event(); calls=[]
            def recover():
                with open(p/'lock','a') as other:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(other,fcntl.LOCK_EX|fcntl.LOCK_NB)
                calls.append(1)
                if len(calls)==2: stop.set()
            Orchestrator(ParallelBacklog(p/'db'),{},p/'lock',recover_ledger=recover).serve(stop)
            self.assertEqual(len(calls),2)
    def test_competing_owner_blocks_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); calls=[]
            with open(p/'lock','a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):
                    Orchestrator(ParallelBacklog(p/'db'),{},p/'lock',recover_ledger=lambda:calls.append(1)).serve(threading.Event(),admit=lambda:calls.append('admit'))
            self.assertEqual(calls,[])
