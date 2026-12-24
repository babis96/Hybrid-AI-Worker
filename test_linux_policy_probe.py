import json,subprocess,sys,unittest
from pathlib import Path
class KernelPolicyTests(unittest.TestCase):
    def probe(self,name):
        return json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('linux_policy_probe.py')),name],timeout=10))
    def test_landlock(self):
        r=self.probe('landlock')
        self.assertGreaterEqual(r['abi'],7)
        self.assertIs(r['read_denied'],True)
    def test_seccomp(self):
        self.assertEqual(self.probe('seccomp'),{'syscall_denied':True})
