import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import upgrade_scheduled_batch as upgrade
from parallel_backlog import ParallelBacklog


class UpgradeTests(unittest.TestCase):
    def test_bad_sha_never_invokes_commands(self):
        with patch.object(upgrade, 'cmd', side_effect=AssertionError):
            for value in ('main', '../escape', upgrade.OLD, 'a' * 39):
                with self.assertRaises(ValueError):
                    upgrade.install(value)

    def test_rollback_detects_batch_rows_and_active_slot(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); q = ParallelBacklog(p / 'service-backlog.db')
            self.assertFalse(upgrade.has_batch(p))
            q.add_task('legacy', {'lane':'scheduled','repository':'example/repo','files':['a.mjs']})
            self.assertFalse(upgrade.has_batch(p))
            arm = p / 'scheduled-doc-arm.json'
            arm.write_text(json.dumps({'id':'HW-SCHEDULED-001'})); arm.chmod(0o600)
            self.assertTrue(upgrade.has_batch(p))
            arm.unlink()
            q.add_task('HW-SCHEDULED-001', {'lane':'scheduled','repository':'example/repo',
                                            'files':['b.mjs'],'batch':True})
            self.assertTrue(upgrade.has_batch(p))

    def test_idle_rejects_running(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); q = ParallelBacklog(p / 'service-backlog.db')
            q.add_task('one', {'lane':'scheduled','repository':'example/repo','files':['a.mjs']})
            upgrade.idle(p / 'service-backlog.db')
            q.claim_lane('scheduled')
            with self.assertRaises(ValueError):
                upgrade.idle(p / 'service-backlog.db')

    def test_private_file_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'config'; f.write_bytes(b'{}'); f.chmod(0o600)
            self.assertEqual(upgrade.private_bytes(f), b'{}')
            f.chmod(0o644)
            with self.assertRaises(ValueError):
                upgrade.private_bytes(f)
            f.chmod(0o600)
            (Path(d) / 'link').symlink_to(f)
            with self.assertRaises(OSError):
                upgrade.private_bytes(Path(d) / 'link')

    def simulate_switch(self, failure=None):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); p = home / '.config/hybrid-worker'; p.mkdir(parents=True, mode=0o700)
            config = p / 'service-config.json'
            original = b'{"free_only":true,"billing_disabled_confirmed":true}'
            config.write_bytes(original); config.chmod(0o600)
            queue = ParallelBacklog(p / 'service-backlog.db')
            parent = home / '.local/share/hybrid-worker/runtime-upgrade'
            old, new = parent / upgrade.OLD / 'orchestrator_service.py', parent / ('a' * 40) / 'orchestrator_service.py'
            new.parent.mkdir(parents=True)
            unit = home / '.config/systemd/user'
            override = unit / (upgrade.UNIT + '.d') / 'zzzzzzz-hybrid-scheduled.conf'
            state = {'running': old, 'starts': 0}
            def props():
                configured = new if override.exists() else old
                return {'ActiveState': 'active' if state['running'] else 'inactive',
                        'ExecStart': 'path=/usr/bin/python3 ; script=' + str(configured),
                        'running': state['running']}
            def command(args, **kw):
                if args[:2] == ['systemd-analyze', '--user']:
                    return str(unit)
                if args[:3] == ['systemctl', '--user', 'stop']:
                    state['running'] = None
                if args[:3] == ['systemctl', '--user', 'start']:
                    state['starts'] += 1
                    if override.exists() and failure:
                        if failure == 'batch':
                            queue.add_task('HW-SCHEDULED-001', {'lane':'scheduled','repository':'example/repo',
                                                               'files':['a.mjs'],'batch':True})
                        raise RuntimeError('simulated start failure')
                    state['running'] = new if override.exists() else old
                return ''
            def git(args, **kw):
                return 'a' * 40 if args == ['rev-parse', 'HEAD'] else ''
            with patch.object(upgrade.Path, 'home', return_value=home), \
                 patch.object(upgrade, 'properties', side_effect=props), \
                 patch.object(upgrade, 'matches', side_effect=lambda v, path: v['running'] == path), \
                 patch.object(upgrade, 'cmd', side_effect=command), \
                 patch.object(upgrade, 'git', side_effect=git), patch.object(upgrade.time, 'sleep'):
                if failure:
                    with self.assertRaises(RuntimeError): upgrade.install('a' * 40)
                else:
                    self.assertEqual(upgrade.install('a' * 40), new.parent)
            self.assertEqual(config.read_bytes(), original)
            if failure == 'batch':
                self.assertIsNone(state['running']); self.assertTrue(override.exists())
            elif failure:
                self.assertEqual(state['running'], old); self.assertFalse(override.exists())
            else:
                self.assertEqual(state['running'], new); self.assertTrue(override.exists())

    def test_switch_and_rollback(self):
        for failure in (None, 'clean', 'batch'):
            with self.subTest(failure=failure): self.simulate_switch(failure)


if __name__ == '__main__': unittest.main()
