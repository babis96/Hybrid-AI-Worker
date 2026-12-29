"""Offline batch admission tests using the real SQLite queue and a fake Docs store."""
import hashlib
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import scheduled_doc
from oauth_transport import private_read, private_write
from parallel_backlog import ParallelBacklog
from scheduled_batch import admit_document, batch_rows, ready, read_download
from test_scheduled_doc import Store


def result(status):
    evidence = {'executed': 3, 'output_sha256': 'c' * 64, 'evidence_trust': 'process-reported'}
    return {'status': status, 'baseline': dict(evidence, status='FAIL', exit_code=1),
            'candidate': dict(evidence, status=status, exit_code=0 if status == 'PASS' else 1),
            'candidate_sha256': 'b' * 64, 'attempts': 1}


def config(n, root):
    tasks = []
    for i in range(1, n + 1):
        id = f'HW-SCHEDULED-{i:03d}'
        tasks.append(dict(id=id, path=f'module-{i:03d}.mjs',
                          test=f'module-{i:03d}.test.mjs',
                          objective='Synthetic fixture',
                          depends=[] if i == 1 else [f'HW-SCHEDULED-{i-1:03d}']))
    return {'commit': 'a' * 40, 'scheduled_tasks': tasks}, {
        'cp_repository': 'example/fixture', 'cp_checkout': str(root),
        'scheduled_downloads': str(root)}


class BatchTests(unittest.TestCase):
    def test_one_hundred_sequential_cycles(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            c, cfg = config(100, p)
            rows = batch_rows(c, cfg)
            q = ParallelBacklog(p / 'queue.db')
            store = Store()
            def inventory(root, commit, paths, allowed):
                return {paths[0]: b'old', paths[1]: b'tests'}
            with patch('scheduled_doc.inventory', side_effect=inventory), patch('scheduled_doc.connect', return_value=store):
                for i, (id, row) in enumerate(rows):
                    self.assertFalse(admit_document(q, p, cfg, id, row))
                    arm = json.loads(private_read(p / 'scheduled-doc-arm.json'))
                    self.assertEqual(arm['id'], id)
                    if i < len(rows) - 1:
                        other, other_row = rows[i + 1]
                        self.assertFalse(admit_document(q, p, cfg, other, other_row))
                        self.assertEqual(json.loads(private_read(p / 'scheduled-doc-arm.json')), arm)
                    edit = dict(path=row['cp']['path'], before_sha256=arm['digest'],
                                nonce=arm['nonce'], replacement='new')
                    download = p / ('cp003-proposal-' + arm['nonce'] + '.txt')
                    download.write_text('CP003_PROPOSAL:' + json.dumps([edit]))
                    self.assertTrue(admit_document(q, p, cfg, id, row))
                    claim = q.claim_lane('scheduled')
                    self.assertEqual(claim[0], id)
                    self.assertTrue(q.finish(id, claim[2], result('PASS')))
                    self.assertFalse(admit_document(q, p, cfg, id, row))
                    self.assertIsNone(store.pending())
                    self.assertFalse((p / 'scheduled-doc-arm.json').exists())
            self.assertEqual(len(store.lines), 100)
            self.assertEqual(len(q.completed()), 100)

    def test_failed_dependency_and_stale_nonce(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); c, cfg = config(2, p); rows = batch_rows(c, cfg)
            q = ParallelBacklog(p / 'queue.db'); store = Store()
            with patch('scheduled_doc.inventory', side_effect=lambda r, c, paths, a: {paths[0]: b'old', paths[1]: b'tests'}), patch('scheduled_doc.connect', return_value=store):
                id, row = rows[0]
                self.assertFalse(admit_document(q, p, cfg, id, row))
                a = json.loads(private_read(p / 'scheduled-doc-arm.json'))
                bad = dict(path=row['cp']['path'], before_sha256=a['digest'], nonce='0'*32, replacement='new')
                with self.assertRaises(ValueError):
                    scheduled_doc.receive(p, row, 'CP003_PROPOSAL:' + json.dumps([bad]))
                bad['nonce'] = a['nonce']
                scheduled_doc.receive(p, row, 'CP003_PROPOSAL:' + json.dumps([bad]))
                self.assertTrue(admit_document(q, p, cfg, id, row))
                claim = q.claim_lane('scheduled'); q.finish(id, claim[2], result('FAIL'))
                admit_document(q, p, cfg, id, row)
                self.assertFalse(ready(q, [id]))
                self.assertFalse(admit_document(q, p, cfg, *rows[1]))
                self.assertIsNone(store.pending())

    def test_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for change in (
                lambda c: c['scheduled_tasks'].append(c['scheduled_tasks'][0]),
                lambda c: c['scheduled_tasks'][0].update(path='../escape.mjs'),
                lambda c: c['scheduled_tasks'][0].update(depends=['HW-SCHEDULED-002']),
                lambda c: c['scheduled_tasks'][1].update(path='module-001.mjs'),
                lambda c: c.update(commit='main'),
                lambda c: c.update(scheduled_tasks=[{}] * 129),
                lambda c: c['scheduled_tasks'][0].update(test='module-001.mjs'),
            ):
                c, cfg = config(2, p); change(c)
                with self.assertRaises(ValueError): batch_rows(c, cfg)
            c, cfg = config(0, p)
            self.assertEqual(batch_rows(c, cfg), [])

    def test_download_size_and_symlinks(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); f = p / 'file'; f.write_bytes(b'hello')
            self.assertEqual(read_download(f), 'hello')
            (p / 'link').symlink_to(f)
            with self.assertRaises(OSError): read_download(p / 'link')
            f.write_bytes(b'x' * 65537)
            with self.assertRaises(ValueError): read_download(f)

    def test_incomplete_batch_evidence_cannot_be_logged(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); store = Store()
            row = {'batch': True, 'cp': {'id': 'HW-SCHEDULED-001', 'path': 'module.mjs',
                                        'test': 'module.test.mjs', 'objective': 'fixture'},
                   'root': d, 'commit': 'a' * 40}
            with patch('scheduled_doc.inventory', return_value={'module.mjs': b'old', 'module.test.mjs': b'tests'}):
                scheduled_doc.publish(store, p, row)
            with self.assertRaises(ValueError):
                scheduled_doc.finalize(store, p, row, {'status': 'PASS'})
            self.assertFalse(store.lines)
            self.assertTrue((p / 'scheduled-doc-arm.json').exists())

    def test_identity_change_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); c, cfg = config(1, p); id, row = batch_rows(c, cfg)[0]
            q = ParallelBacklog(p / 'queue.db'); q.add_task(id, row)
            row['cp']['objective'] = 'Changed after admission'
            with self.assertRaises(ValueError): admit_document(q, p, cfg, id, row)
    def test_delivery_branch_is_unique_and_candidate_is_bound(self):
        from cp_service import delivery_plan
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); c, cfg = config(2, p); rows = batch_rows(c, cfg)
            branches = []
            for id, row in rows:
                e = {'path': row['cp']['path'], 'before_sha256': hashlib.sha256(b'old').hexdigest(),
                     'replacement': 'new'}
                private_write(p / (id + '.candidate.json'), json.dumps(e))
                r = dict(result('PASS'), candidate_sha256=hashlib.sha256(b'new').hexdigest())
                with patch('cp_service.inventory', return_value={e['path']: b'old'}):
                    plan = delivery_plan(p, row, r)
                    branches.append(plan['branch'])
                    with self.assertRaises(ValueError):
                        delivery_plan(p, row, dict(r, candidate_sha256='0' * 64))
            self.assertEqual(len(set(branches)), 2)


class AdmissionRoutingTests(unittest.TestCase):
    def test_docs_never_falls_through_to_legacy_capture(self):
        from scheduled_batch import admit_cp
        rows = [('legacy', {'lane': 'scheduled'}), ('batch', {'lane': 'scheduled', 'batch': True}),
                ('api', {'lane': 'free-api', 'repository': 'example/fixture', 'files': ['a.mjs']})]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); q = ParallelBacklog(p / 'queue.db')
            with patch('cp_service.rows', return_value=iter(rows)), patch('scheduled_batch.admit_document') as docs, patch('cp_capture.collect') as legacy:
                admit_cp(q, p, {'scheduled_doc_enabled': True})
                self.assertEqual(docs.call_count, 2)
                legacy.assert_not_called()
            self.assertIsNotNone(q.claim_lane('free-api'))
            self.assertIsNone(q.claim_lane('scheduled'))

    def test_batch_never_uses_legacy_capture(self):
        from scheduled_batch import admit_cp
        rows = [('batch', {'lane': 'scheduled', 'batch': True})]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d); q = ParallelBacklog(p / 'queue.db')
            with patch('cp_service.rows', return_value=iter(rows)), patch('cp_capture.collect') as legacy:
                admit_cp(q, p, {'scheduled_doc_enabled': False})
                legacy.assert_not_called()
            self.assertIsNone(q.claim_lane('scheduled'))

if __name__ == '__main__': unittest.main()
