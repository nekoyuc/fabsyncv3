"""Durability, evidence freshness and shared-read regressions in disposable projects."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
import os
import time
import threading
from unittest.mock import patch

from test_web import WebFixture
from fab_sync.web import design, file_keys
from fab_sync.web.v3_policy import resources
from fab_sync.web.workspace import Workspace


class StorageUITests(WebFixture):
    def running(self, channel='jobs'):
        job = {'id': 'live-task', 'channel': 'orchestrator' if channel == 'jobs' else 'guide',
               'status': 'running', 'v3': True, 'started_at': '2026-01-01T00:00:00+00:00',
               'runtime_instance': {'id': 'attempt-1'}, 'codex_turn_id': 'turn-1'}
        self.workspace.mutate('lamp', lambda s: s.setdefault(channel, []).append(deepcopy(job)))
        return job

    def raw(self):
        db, _ = self.workspace._connect('lamp')
        try:
            return db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
        finally:
            db.close()

    def trace(self, operation):
        original = self.workspace._connect
        statements = []
        def connect(slug):
            db, root = original(slug)
            db.set_trace_callback(statements.append)
            return db, root
        with patch.object(self.workspace, '_connect', connect):
            result = operation()
        return result, statements

    def test_progress_avoids_main_row_and_survives_restart_then_atomic_finish(self):
        job = self.running()
        before = self.raw()
        usage = {'last': {'totalTokens': 17}, 'total': {'totalTokens': 99}}
        accepted, sql = self.trace(lambda: self.workspace.record_progress('lamp', job,
            {'usage': usage, 'usage_turn_id': 'turn-1'}, {'title': 'Command completed', 'detail': 'Durable detail'}))
        self.assertTrue(accepted)
        self.assertFalse(any('FROM WORKSPACE ' in q.upper() or 'INTO WORKSPACE ' in q.upper() for q in sql))
        self.assertEqual(self.raw(), before)
        restarted = Workspace(self.repo)
        state = restarted.snapshot('lamp')
        self.assertEqual(state['jobs'][0]['turn_usage']['turn-1'], usage)
        self.assertEqual(state['activity'][-1]['detail'], 'Durable detail')
        version = state['version']
        def fail(s):
            s['jobs'][0]['status'] = 'complete'
            raise ValueError('Simulated rejected critical mutation')
        with self.assertRaises(ValueError):
            restarted.mutate('lamp', fail)
        self.assertEqual(restarted.snapshot('lamp')['jobs'][0]['usage'], usage)
        restarted.mutate('lamp', lambda s: s['jobs'][0].update(status='complete', finished_at='2026-01-01T00:01:00+00:00'))
        final = restarted.snapshot('lamp')
        self.assertEqual(final['version'], version + 1)
        self.assertEqual(final['jobs'][0]['usage'], usage)
        self.assertEqual(final['activity'][-1]['detail'], 'Durable detail')
        db, _ = restarted._connect('lamp')
        try:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM workspace_progress').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM workspace_activity').fetchone()[0], 0)
        finally:
            db.close()
        self.assertFalse(restarted.record_progress('lamp', job, {'quiet_since': None}))

    def test_old_attempt_and_turn_cannot_overwrite_current_progress(self):
        job = self.running()
        self.workspace.mutate('lamp', lambda s: s['jobs'][0].update(codex_turn_id='turn-2'))
        self.assertFalse(self.workspace.record_progress('lamp', job, {'usage': {'last': {'totalTokens': 999}}}))
        job['codex_turn_id'] = 'turn-2'
        self.assertFalse(self.workspace.record_progress('lamp', job, {'usage_turn_id': 'turn-1', 'usage': {}}))
        self.assertTrue(self.workspace.record_progress('lamp', job, {'quiet_since': None}))
        self.workspace.mutate('lamp', lambda s: s['jobs'][0].update(runtime_instance={'id': 'attempt-2'}))
        self.assertFalse(self.workspace.record_progress('lamp', job))
        with self.assertRaises(ValueError):
            self.workspace.record_progress('lamp', job, {'status': 'complete'})

    def test_unchanged_reads_are_small_and_resources_match_full_reader(self):
        job = self.running()
        self.workspace.record_progress('lamp', job, {'usage': {'last': {'totalTokens': 42}}})
        state = self.workspace.snapshot('lamp')
        with patch('fab_sync.web.v3_policy.now', return_value='2026-01-01T00:02:00+00:00'):
            update, sql = self.trace(lambda: self.workspace.updates('lamp', version=state['version'],
                after_activity=state['sync']['activity_cursor']))
            self.assertEqual(update['v3_resources'], resources(state))
        self.assertFalse(any('FROM WORKSPACE ' in q.upper() for q in sql))
        self.assertEqual(update['project_status'], state['project_status'])
        self.assertEqual(update['channel_status'], state['channel_status'])
        self.assertEqual(update['activity'], [])
        self.assertNotIn('jobs', update)
        self.workspace.record_progress('lamp', job, activity={'title': 'Next command'})
        delta = self.workspace.updates('lamp', version=state['version'], after_activity=state['sync']['activity_cursor'])
        self.assertEqual([a['title'] for a in delta['activity']], ['Next command'])
        self.assertGreater(delta['sync']['progress_revision'], state['sync']['progress_revision'])
        mismatch = self.workspace.updates('lamp', version=-1)
        self.assertNotIn('progress', mismatch)
        self.assertNotIn('activity', mismatch)

    def test_guide_progress_and_noop_mutation_keep_overlay(self):
        job = self.running('guide_jobs')
        self.assertTrue(self.workspace.record_progress('lamp', job, {'quiet_since': 'quiet'}, channel='guide_jobs'))
        before = self.raw()
        self.workspace.mutate('lamp', lambda s: None)
        self.assertEqual(self.raw(), before)
        self.assertEqual(self.workspace.snapshot('lamp')['guide_jobs'][0]['quiet_since'], 'quiet')

    def test_projection_rebuilds_for_legacy_direct_writer_and_epoch_changes(self):
        before = self.workspace.snapshot('lamp')
        db, _ = self.workspace._connect('lamp')
        try:
            state = json.loads(self.raw())
            state['version'] += 1
            state['brief'] = 'A legacy write'
            with db:
                db.execute('UPDATE workspace SET body=? WHERE id=1', (json.dumps(state),))
        finally:
            db.close()
        update = self.workspace.updates('lamp', version=before['version'])
        self.assertEqual(update['version'], state['version'])
        self.assertNotEqual(Workspace(self.repo).snapshot('lamp')['sync']['epoch'], before['sync']['epoch'])

    def test_result_file_freshness_is_independent_of_content_revision(self):
        path = self.project / 'artifacts/result.txt'
        path.write_text('original')
        archive = self.project / 'artifacts/preserved.txt'
        archive.write_text('original')
        ref = {'kind': 'artifact', 'target': 'artifacts/result.txt', 'archived_path': 'artifacts/preserved.txt',
               'sha256': hashlib.sha256(b'original').hexdigest()}
        result = {'id': 'result-1', 'outcome_keys': [], 'scope_bindings': {}, 'requirement_tokens': {},
                  'pinned_evidence': [ref], 'criteria': []}
        self.workspace.mutate('lamp', lambda s: s['result_packages'].update({'result-1': result}))
        version = self.workspace.snapshot('lamp')['version']
        self.assertEqual(self.workspace.updates('lamp', version=version)['result_freshness'][0]['stale_reason'], '')
        stat = path.stat()
        path.write_text('modified')
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        update = self.workspace.updates('lamp', version=version)
        self.assertEqual(update['version'], version)
        self.assertIn('changed', update['result_freshness'][0]['stale_reason'])
        path.write_text('original')
        archive.unlink()
        self.assertIn('unavailable', self.workspace.updates('lamp', version=version)['result_freshness'][0]['stale_reason'])

    def test_runtime_visibility_preserves_ids_promotes_evidence_and_user_tmp(self):
        bundle = self.project / 'artifacts/tmp/appimage_extracted_abc'
        bundle.mkdir(parents=True)
        (bundle / 'AppRun').write_text('runtime')
        paths = ['artifacts/tmp/appimage_extracted_abc/hidden.md',
                 'artifacts/tmp/appimage_extracted_abc/evidence.md', 'artifacts/tmp/user-output.txt']
        for relative in paths:
            (self.project / relative).write_text('# Evidence')
        state = self.workspace.snapshot('lamp')
        keys = file_keys.register(self.workspace, 'lamp', state, [{'path': p} for p in paths])
        self.workspace.mutate('lamp', lambda s: s.setdefault('artifact_metadata', {}).update({paths[1]: {'title': 'Cited evidence'}}))
        files = {f['path']: f for f in self.workspace.artifacts('lamp')}
        self.assertNotIn(paths[0], files)
        self.assertIn(paths[1], files)
        self.assertIn(paths[2], files)
        self.assertEqual(files[paths[1]]['file_key'], keys[paths[1]]['file_key'])
        self.assertEqual(file_keys.resolve(self.workspace, 'lamp', keys[paths[0]]['file_key'])['target'], paths[0])
        self.assertTrue((self.project / paths[0]).is_file())
        self.workspace.mutate('lamp', lambda s: s['activity'].append({'id':'citation', 'at':'now',
            'channel':'orchestrator','title':'Evidence','references':[{'kind':'artifact','target':paths[0]}]}))
        self.assertIn(paths[0], {f['path'] for f in self.workspace.artifacts('lamp')})

    def test_settled_file_ids_use_targeted_queries(self):
        state = self.workspace.snapshot('lamp')
        paths = [f'artifacts/registry-{n}.txt' for n in range(850)]
        for relative in paths:
            (self.project / relative).write_text('Stable identity')
        registered = file_keys.register(self.workspace, 'lamp', state, [{'path': p} for p in paths])
        small = {'artifact_metadata': {paths[2]: {}}, 'documents': {}}
        result, sql = self.trace(lambda: file_keys.register(self.workspace, 'lamp', small))
        self.assertEqual(result[paths[2]]['file_key'], registered[paths[2]]['file_key'])
        selects = [q for q in sql if 'FROM FILE_KEY' in q.upper()]
        self.assertTrue(selects)
        self.assertTrue(all('WHERE' in q.upper() for q in selects), selects)

    def test_document_versions_and_supersession_survive_runtime_filter(self):
        bundle = self.project / 'artifacts/tmp/appimage_extracted_evidence'
        bundle.mkdir(parents=True)
        (bundle/'AppRun').write_text('runtime')
        predecessor = 'artifacts/earlier.txt'
        successor = 'artifacts/tmp/appimage_extracted_evidence/replacement.txt'
        document_path = 'artifacts/tmp/appimage_extracted_evidence/client-note.md'
        for relative in (predecessor, successor, document_path):
            (self.project/relative).write_text('Preserved evidence')
        def update(s):
            s['artifact_metadata'] = {successor: {'relationships': [{'kind':'artifact','target':predecessor,
                'relation':'supersedes','scope':'Entire record','reason':'Checked replacement','whole_artifact':True}]}}
            s['documents'] = {'0000000000000001': {'id':'0000000000000001','title':'Client note','version':1,
                'origin':'human_note','created_by':'Human','part_ids':[],
                'versions':[{'path':document_path,'version':1,'created_at':'2026-01-01T00:00:00+00:00'}]}}
            s['external_records'] = {'external-1': {'id':'external-1','evidence':[
                {'kind':'document','target':'0000000000000001@1'}]}}
        self.workspace.mutate('lamp', update)
        files = {f['path']: f for f in self.workspace.artifacts('lamp')}
        self.assertEqual(files[predecessor]['currency'], 'superseded')
        self.assertEqual(files[predecessor]['superseded_by'][0]['target'], successor)
        self.assertEqual(files[document_path]['document_id'], '0000000000000001')
        self.assertTrue(files[document_path]['external_evidence'])
        self.assertEqual(files[document_path]['external_record_ids'], ['external-1'])

    def test_catalog_single_flight_and_file_changes_invalidate(self):
        path = self.project / 'artifacts/output.txt'
        path.write_text('first')
        original = design.catalog
        calls = []
        def build(*args, **kwargs):
            calls.append(1)
            time.sleep(.03)
            return original(*args, **kwargs)
        with patch.object(design, 'catalog', build):
            with ThreadPoolExecutor(max_workers=5) as pool:
                results = list(pool.map(lambda _: self.workspace.catalog_cache.get('lamp'), range(5)))
            self.assertEqual(len(calls), 1)
            self.assertEqual(len({r['revision'] for r in results}), 1)
            stat = path.stat()
            path.write_text('other')
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            changed = self.workspace.catalog_cache.get('lamp', force=True)
            self.assertNotEqual(changed['revision'], results[0]['revision'])
            self.assertEqual(len(calls), 2)
            path.unlink()
            removed = self.workspace.catalog_cache.get('lamp', force=True)
            self.assertNotIn('artifacts/output.txt', {f['path'] for f in removed['files']})

    def test_status_poll_does_not_wait_for_periodic_filesystem_scan(self):
        from fab_sync.web import catalog_cache
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        original = catalog_cache.candidates
        def slow(*args):
            entered.set()
            release.wait(3)
            try:
                yield from original(*args)
            finally:
                finished.set()
        version = self.workspace.snapshot('lamp')['version']
        try:
            with patch.object(catalog_cache, 'candidates', slow):
                start = time.monotonic()
                result = self.workspace.updates('lamp', version=version)
                self.assertLess(time.monotonic()-start, 1)
                self.assertEqual(result['project_status']['state'], 'idle')
                self.assertTrue(entered.wait(1))
                release.set()
                self.assertTrue(finished.wait(2))
        finally:
            release.set()
