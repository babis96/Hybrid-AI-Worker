import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from oauth_transport import private_dir, private_read, private_write

@unittest.skipUnless(hasattr(os, 'getuid') and hasattr(os, 'O_NOFOLLOW'), 'POSIX required')
class PrivateStorageTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.env = patch.dict(os.environ, {'HOME': self.home.name})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_roundtrip(self):
        p = private_dir()
        self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o700)
        f = p / 'fixture'
        private_write(f, 'synthetic')
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.assertEqual(private_read(f), 'synthetic')

    def test_reject_insecure_directory(self):
        p = private_dir()
        p.chmod(0o755)
        with self.assertRaises(ValueError):
            private_dir()

    def test_reject_insecure_file(self):
        p = private_dir()
        f = p / 'fixture'
        private_write(f, 'synthetic')
        f.chmod(0o644)
        with self.assertRaises(ValueError):
            private_read(f)

    def test_reject_symlink(self):
        p = private_dir()
        f = p / 'fixture'
        private_write(f, 'synthetic')
        link = p / 'link'
        link.symlink_to(f)
        with self.assertRaises(OSError):
            private_read(link)

if __name__ == '__main__':
    unittest.main()
