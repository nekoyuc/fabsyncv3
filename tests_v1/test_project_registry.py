import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from fab_sync.project_registry import (IDENTITY_FILE, find_project, project_location,
    read_json, register_project, resolve_project)
from fab_sync.knowledge_sources import check_sources, import_source
from fab_sync.app_server import AppServerClient, AppServerError, ExecutionLogger, _validated_resume_directory


class ExternalProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'fab_sync'
        self.repo.mkdir()
        self.project = self.base / 'external' / 'cabinet'
        self.project.mkdir(parents=True)

    def test_identity_survives_relocation_and_source_name_is_project_scoped(self):
        first = register_project(self.repo, self.project, 'cabinet')
        other = self.base / 'another-machine-copy'
        shutil.copytree(self.project, other)
        rebound = register_project(self.repo, other, 'cabinet')
        self.assertEqual(first['project_id'], rebound['project_id'])
        self.assertEqual(project_location(self.repo, 'cabinet'), other)
        for slug, directory in [('cabinet', other), ('lamp', self.base / 'lamp')]:
            directory.mkdir(exist_ok=True)
            register_project(self.repo, directory, slug)
            (directory / 'note.txt').write_text('different project ' + slug)
            import_source(self.repo, slug, 'note.txt', category='observation', description='note', source_id='S01')
        self.assertEqual(check_sources(self.repo)['status'], 'pass')
        self.assertNotEqual(find_project(self.repo, 'cabinet')['project_id'], find_project(self.repo, 'lamp')['project_id'])

    def test_wrong_project_or_missing_manifest_is_not_silently_rebound(self):
        register_project(self.repo, self.project, 'cabinet')
        other = self.base / 'other'
        other.mkdir()
        with self.assertRaisesRegex(ValueError, 'missing its identity'):
            register_project(self.repo, other, 'cabinet')
        register_project(self.repo, other, 'other')
        with self.assertRaisesRegex(ValueError, 'different project'):
            register_project(self.repo, other, 'cabinet')
        (self.project / IDENTITY_FILE).unlink()
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            resolve_project(self.repo, 'cabinet')

    def test_external_defaults_and_inside_repo_rejection(self):
        project = resolve_project(self.repo, 'new-job')
        self.assertEqual(project, self.base / 'fab_sync_projects/new-job')
        self.assertFalse((self.repo / 'projects').exists())
        with self.assertRaisesRegex(ValueError, 'outside'):
            resolve_project(self.repo, 'inside', projects_root=self.repo / 'projects')
        with self.assertRaisesRegex(ValueError, 'outside'):
            resolve_project(self.repo, 'parent', project_directory=self.base)
        link = self.base / 'link'
        link.symlink_to(self.repo, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'outside'):
            resolve_project(self.repo, 'escape', projects_root=link)

    def test_refresh_keeps_old_evidence_and_missing_original_is_not_invalid_knowledge(self):
        register_project(self.repo, self.project, 'cabinet')
        path = self.project / 'note.txt'
        path.write_text('first reading')
        first = import_source(self.repo, 'cabinet', 'note.txt', category='observation', description='Measured note')
        path.write_text('corrected reading')
        check = check_sources(self.repo, refresh=True)
        self.assertTrue(check['findings'][0]['knowledge_review_required'])
        sources = read_json(self.repo / 'knowledge/sources/cabinet.json')['sources']
        self.assertEqual(len(sources), 1)
        self.assertEqual(len(sources[0]['versions']), 2)
        self.assertTrue(check_sources(self.repo)['findings'][0]['knowledge_review_required'])
        self.assertEqual(sources[0]['versions'][0]['sha256'], first['sha256'])
        snapshot = self.repo / 'knowledge' / sources[0]['versions'][0]['snapshot_path']
        self.assertEqual(snapshot.read_text(), 'first reading')
        path.unlink()
        self.assertEqual(check_sources(self.repo)['status'], 'pass')
        shutil.rmtree(self.project)
        self.assertEqual(check_sources(self.repo)['status'], 'pass')
        snapshot.write_text('tampered')
        self.assertEqual(check_sources(self.repo)['status'], 'fail')

    def test_identity_is_checked_even_before_sources_are_imported(self):
        register_project(self.repo, self.project, 'cabinet')
        identity = read_json(self.project / IDENTITY_FILE)
        identity['project_id'] = '00000000-0000-0000-0000-000000000000'
        (self.project / IDENTITY_FILE).write_text(json.dumps(identity))
        report = check_sources(self.repo)
        self.assertEqual(report['status'], 'fail')
        self.assertIn('identity mismatch', report['errors'][0])

    def test_moved_source_keeps_id_and_hash_and_escape_is_rejected(self):
        register_project(self.repo, self.project, 'cabinet')
        path = self.project / 'old.txt'
        path.write_text('same bytes')
        first = import_source(self.repo, 'cabinet', 'old.txt', category='note', description='note')
        path.rename(self.project / 'new.txt')
        second = import_source(self.repo, 'cabinet', 'new.txt', category='note', description='note', source_id=first['source_id'])
        self.assertEqual(first, second)
        with self.assertRaisesRegex(ValueError, 'escapes'):
            import_source(self.repo, 'cabinet', '../../outside.txt', category='note', description='bad path')

    def test_old_resume_prefix_resolves_inside_selected_project(self):
        register_project(self.repo, self.project, 'cabinet', legacy_locations=['projects/cabinet', '/old/fab_sync/projects/cabinet'])
        run = self.project / 'artifacts/runs/one'
        run.mkdir(parents=True)
        (run / 'request.txt').write_text('make cabinet')
        for value in ['projects/cabinet/artifacts/runs/one', '/old/fab_sync/projects/cabinet/artifacts/runs/one', str(run)]:
            self.assertEqual(_validated_resume_directory(self.project, 'make cabinet', Path(value)), run)
        with self.assertRaises(AppServerError):
            _validated_resume_directory(self.project, 'different request', run)
        other = self.base / 'other/artifacts/runs/one'
        other.mkdir(parents=True)
        (other / 'request.txt').write_text('make cabinet')
        with self.assertRaises(AppServerError):
            _validated_resume_directory(self.project, 'make cabinet', other)

    def test_external_thread_loads_shared_guidance_but_uses_project_cwd(self):
        (self.repo / 'knowledge').mkdir()
        (self.repo / 'knowledge/timing.md').write_text('SHARED GUIDANCE SENTINEL')
        client = AppServerClient(project_root=self.repo, run_root=self.project)
        calls = []
        def request(method, params, **kwargs):
            calls.append((method, params))
            return {'thread': {'id': 'one'}} if method == 'thread/start' else {'data': []}
        with mock.patch.object(client, 'request', side_effect=request):
            client.start_thread(instructions='test', fabsync_tools=set(), blender_tools=set())
        params = calls[0][1]
        self.assertEqual(params['cwd'], str(self.project))
        self.assertIn('SHARED GUIDANCE SENTINEL', params['baseInstructions'])
        self.assertIn(str(self.repo / 'state/inventory.json'), ' '.join(client.command()))
        logger = ExecutionLogger(io.StringIO())
        # Stop at dispatch: inspect the permission boundary without starting a model turn.
        with mock.patch.object(client, 'request', side_effect=RuntimeError('dispatch')) as dispatch:
            with self.assertRaisesRegex(RuntimeError, 'dispatch'):
                client.run_turn(thread_id='one', prompt='test', logger=logger, stage='test')
        turn = dispatch.call_args.args[1]
        self.assertEqual(turn['cwd'], str(self.project))
        self.assertEqual(turn['sandboxPolicy']['writableRoots'], [str(self.project)])


if __name__ == '__main__':
    unittest.main()
