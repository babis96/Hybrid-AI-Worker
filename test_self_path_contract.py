import unittest
from task_policy import path_ok


class PathContract(unittest.TestCase):
    def test_rejects_git_metadata_aliases(self):
        paths = (".git/hooks/x.py", ".GiT/hooks/x.py", "pkg/.git./hooks/x.py", "pkg/.GIT.../x.py")
        self.assertFalse(any(path_ok(p) for p in paths))

    def test_accepts_normal_paths(self):
        self.assertTrue(all(path_ok(p) for p in ("lib/worker.py", "docs/.settings.json", "test_suite.py")))

    def test_rejects_traversal_and_absolute_paths(self):
        self.assertFalse(any(path_ok(p) for p in ("../x.py", "/x.py", "a/../x.py", "a//x.py")))


if __name__ == "__main__":
    unittest.main()
