"""Reject incomplete or inconsistent process-reported TAP summaries."""
import unittest
import shutil
import subprocess
import tempfile
from pathlib import Path
from cp_runner import parse_tap


def tap(**override):
    counts = dict(tests=3, **{'pass': 3}, fail=0, cancelled=0, skipped=0, todo=0)
    counts.update(override)
    return b'TAP version 13\n' + b''.join(f'# {k} {v}\n'.encode() for k, v in counts.items())


class TapGateTests(unittest.TestCase):
    def test_complete_pass_and_baseline_failure(self):
        self.assertEqual(parse_tap(tap(), 0)['pass'], 3)
        self.assertEqual(parse_tap(tap(**{'pass': 2, 'fail': 1}), 1)['fail'], 1)

    def test_skipped_todo_cancelled_and_missing_tests(self):
        for changes in ({'skipped': 1}, {'todo': 1}, {'cancelled': 1},
                        {'tests': 2, 'pass': 2}, {'pass': 2}):
            with self.assertRaises(ValueError): parse_tap(tap(**changes), 0)

    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_real_node_summaries_with_trusted_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'fixture.test.mjs'
            for mode in ('pass', 'fail', 'skip'):
                option = ",{skip:true}" if mode == 'skip' else ''
                body = 'throw Error("fixture")' if mode == 'fail' else 'return'
                f.write_text("import test from 'node:test';for(let i=0;i<3;i++)test('case '+i"
                             + option + ",()=>{" + body + "});")
                p = subprocess.run(['node', '--test', '--test-reporter=tap', str(f)],
                                   capture_output=True, timeout=15)
                if mode == 'skip':
                    with self.assertRaises(ValueError): parse_tap(p.stdout, p.returncode)
                else:
                    counts = parse_tap(p.stdout, p.returncode)
                    self.assertEqual(counts['fail'], 3 if mode == 'fail' else 0)

    def test_duplicate_summary_and_exit_mismatch(self):
        for raw, code in ((tap() + b'# pass 3\n', 0), (tap(), 1),
                          (tap(**{'pass': 2, 'fail': 1}), 0), (b'no TAP', 1)):
            with self.assertRaises(ValueError): parse_tap(raw, code)


if __name__ == '__main__': unittest.main()
