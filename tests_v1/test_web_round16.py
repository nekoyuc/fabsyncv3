from concurrent.futures import ThreadPoolExecutor
import os
from unittest.mock import patch

from test_web import WebFixture
from fab_sync.project_registry import register_project
from fab_sync.web.documents import save, detail
from fab_sync.web.workspace import Workspace


class ArtifactDateTests(WebFixture):
    def put(self, path, body='# New design\n'):
        file = self.project / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(body)
        return file

    def catalog(self):
        return {row['path']: row for row in self.workspace.artifacts('lamp')}

    def test_existing_dates_stay_unknown_and_new_registration_survives_restart(self):
        before = self.workspace.snapshot('lamp')
        original = str(self.plan_path.relative_to(self.project))
        rows = self.catalog()
        self.assertIsNone(rows[original]['added_at'])
        self.assertTrue(rows[original]['first_indexed_at'])
        path = 'artifacts/designing/new-concept.md'
        file = self.put(path)
        with patch('fab_sync.web.workspace.now', return_value='2026-10-15T05:00:00+00:00'):
            first = self.catalog()[path]
        self.assertEqual(first['added_at'], '2026-10-15T05:00:00+00:00')
        self.assertEqual(first['added_basis'], 'catalog_registration')
        self.assertEqual(self.workspace.snapshot('lamp'), before)
        reopened = Workspace(self.repo)
        again = {r['path']: r for r in reopened.artifacts('lamp')}
        self.assertEqual(again[path]['added_at'], first['added_at'])
        self.assertIsNone(again[original]['added_at'])
        self.assertEqual(file.read_text(), '# New design\n')

    def test_file_and_description_changes_preserve_added_date(self):
        self.catalog()
        path = 'artifacts/designing/layout.md'
        file = self.put(path)
        first = self.catalog()[path]
        file.write_text('# Revised layout\n')
        os.utime(file, (1800000000, 1800000000))
        changed = self.catalog()[path]
        self.assertEqual(changed['added_at'], first['added_at'])
        self.assertEqual(changed['modified'], 1800000000)
        self.workspace.action('lamp', 'artifact-metadata', {
            'path':path, 'title':'Readable layout', 'summary':'Updated description', 'expected_revision':0})
        described = self.catalog()[path]
        self.assertEqual(described['added_at'], first['added_at'])
        self.assertEqual(described['modified'], changed['modified'])
        self.assertEqual(described['title'], 'Readable layout')

    def test_empty_baseline_concurrent_registration_and_project_isolation(self):
        other = self.base / 'projects/other'
        other.mkdir()
        register_project(self.repo, other, 'other')
        self.assertEqual(self.workspace.artifacts('other'), [])
        path = 'artifacts/concept.md'
        (other / 'artifacts').mkdir(exist_ok=True)
        (other / path).write_text('# Other project\n')
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.workspace.artifacts('other')[0], range(4)))
        self.assertTrue(results[0]['added_at'])
        self.assertEqual(len({r['added_at'] for r in results}), 1)
        self.put(path)
        # The same path in a project's initial catalog has no invented historical date.
        self.assertIsNone(self.catalog()[path]['added_at'])

    def test_document_versions_use_saved_dates_and_metadata_does_not_change_them(self):
        body = {'request_id':'note-first', 'operation':'note', 'title':'Lighting sketch notes',
                'body':'# First lighting concept'}
        first = save(self.workspace, 'lamp', body)
        original = detail(self.workspace, 'lamp', first['id'])
        second = save(self.workspace, 'lamp', {**body, 'request_id':'note-second',
                      'body':'# Revised lighting concept', 'expected_revision':first['revision']}, first['id'])
        current = detail(self.workspace, 'lamp', first['id'])
        saved_at = current['version']['created_at']
        save(self.workspace, 'lamp', {'operation':'metadata', 'request_id':'note-metadata',
             'title':'Revised readable title', 'expected_revision':second['revision']}, first['id'])
        rows = self.catalog()
        self.assertEqual(rows[original['version']['path']]['added_at'], original['version']['created_at'])
        self.assertEqual(rows[current['version']['path']]['added_at'], saved_at)
        self.assertEqual(detail(self.workspace, 'lamp', first['id'])['artifact']['added_at'], saved_at)
        self.assertEqual(rows[current['version']['path']]['added_basis'], 'saved_version')
