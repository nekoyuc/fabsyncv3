from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fab_sync.web.skills import SkillCatalog, description


class SkillCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.skills = self.root / 'app/skills'
        self.personal = self.root / 'codex/skills'
        for name in ['master', 'specialist', 'another']:
            folder = self.skills / name
            folder.mkdir(parents=True)
            (folder / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: Use {name} for this specific purpose.\n---\n# Instructions\nKeep source instructions.\n')
        self.catalog = SkillCatalog(self.root / 'app', self.personal)

    def save(self, name='master', **fields):
        skill = self.catalog.get(name)
        return self.catalog.save(name, {'source_hash': skill['source_hash'],
                                      'revision': skill['guidance'].get('revision', ''), **fields})

    def test_guidance_survives_restart_without_changing_source(self):
        original = (self.skills / 'master/SKILL.md').read_bytes()
        self.save(kind='workflow', skills=['specialist'], use_for='Customer orders',
                  avoid_for='Isolated edits', team_note='Review the geometry before slicing.')
        restarted = SkillCatalog(self.catalog.root, self.personal)
        entry = restarted.get('master')
        self.assertEqual(entry['guidance']['skills'], ['specialist'])
        self.assertEqual(entry['guidance']['team_note'], 'Review the geometry before slicing.')
        self.assertFalse(entry['source_changed'])
        self.assertEqual((self.skills / 'master/SKILL.md').read_bytes(), original)

    def test_missing_skill_and_path_traversal_cannot_read_or_write_files(self):
        for name in ['missing', '../master', str(self.skills / 'master')]:
            with self.assertRaises(FileNotFoundError):
                self.catalog.get(name)
            with self.assertRaises(FileNotFoundError):
                self.catalog.save(name, {})
        self.assertFalse(self.catalog.path.exists())

    def test_source_change_flags_review_and_rejects_stale_form(self):
        old = self.save(team_note='Old guidance')
        (self.skills / 'master/SKILL.md').write_text(old['body'] + '\nNew instructions\n')
        self.assertTrue(self.catalog.get('master')['source_changed'])
        with self.assertRaisesRegex(ValueError, 'source changed'):
            self.catalog.save('master', {**old['guidance'], 'source_hash': old['source_hash']})
        self.save(team_note='Reviewed the updated instructions')
        self.assertFalse(self.catalog.get('master')['source_changed'])

    def test_concurrent_edit_detected_and_other_skill_updates_preserved(self):
        skill = self.catalog.get('master')
        data = {'source_hash': skill['source_hash'], 'team_note': 'First editor'}
        self.catalog.save('master', data)
        with self.assertRaisesRegex(ValueError, 'Someone updated'):
            self.catalog.save('master', {**data, 'team_note': 'Stale editor'})
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda name: self.save(name, team_note=name), ['specialist', 'another']))
        notes = {s['name']: s['guidance']['team_note'] for s in self.catalog.list()}
        self.assertEqual(notes, {'master': 'First editor', 'specialist': 'specialist', 'another': 'another'})

    def test_rejects_invalid_or_recursive_workflow_references(self):
        for fields in [dict(kind='bad'), dict(team_note=[]), dict(skills='specialist'),
                       dict(kind='workflow', skills=['missing']), dict(kind='workflow', skills=['master']),
                       dict(kind='specialist', skills=['specialist'])]:
            with self.assertRaises(ValueError):
                self.save(**fields)
        self.save(kind='workflow', skills=['specialist'])
        with self.assertRaisesRegex(ValueError, 'cycle'):
            self.save('specialist', kind='workflow', skills=['master'])
        self.assertEqual(self.catalog.get('specialist')['guidance'], {})

    def test_honors_codex_home_and_parses_multiline_descriptions(self):
        source = self.personal / 'personal-only/SKILL.md'
        source.parent.mkdir(parents=True)
        source.write_text('Personal instructions')
        with patch.dict('os.environ', {'CODEX_HOME': str(self.personal.parent)}):
            catalog = SkillCatalog(self.catalog.root)
            self.assertEqual(len(catalog.list()), 4)
            self.assertEqual(catalog.get('personal-only')['source_path'], str(source))
        self.assertEqual(description('---\nname: demo\ndescription: >-\n  Prepare an approved model.\n  Use for slicing.\nmetadata:\n  anything: unrelated\n---\n'),
                         'Prepare an approved model. Use for slicing.')

    def shared(self, name, body=None):
        source = self.catalog.shared_root / name / 'SKILL.md'
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(body or f'---\nname: {name}\ndescription: Shared team workflow.\n---\nTeam source.')
        return source

    def test_shared_skills_discovered_without_personal_installation(self):
        source = self.shared('team-workflow')
        self.save('team-workflow', kind='workflow', team_note='Team instruction')
        other_machine = SkillCatalog(self.catalog.root, self.root / 'another-user/skills')
        entries = [s for s in other_machine.list() if s['name']=='team-workflow']
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['name'], 'team-workflow')
        self.assertEqual(entries[0]['scope'], 'shared')
        self.assertEqual(entries[0]['source_path'], str(source))
        self.assertEqual(entries[0]['guidance']['team_note'], 'Team instruction')
        self.assertFalse(entries[0]['source_changed'])
        self.assertEqual(other_machine.locations()['shared'], str(self.catalog.shared_root))

    def test_shared_version_wins_and_source_switch_invalidates_old_editor(self):
        source = self.personal / 'master/SKILL.md'
        source.parent.mkdir(parents=True)
        source.write_text((self.skills / 'master/SKILL.md').read_text())
        (self.skills / 'master/SKILL.md').unlink()
        personal = self.catalog.get('master')
        # Simulate guidance from the older release that allowed personal notes.
        old = {'source_hash': personal['source_hash'], 'source_scope': 'personal',
               'revision': 'legacy', 'team_note': 'Review this workflow'}
        self.catalog.path.parent.mkdir(parents=True)
        self.catalog.path.write_text(json.dumps({'skills': {'master': old}}))
        self.shared('master', personal['body'])  # Same bytes, a different source scope.
        current = self.catalog.get('master')
        self.assertEqual(current['scope'], 'shared')
        self.assertTrue(current['has_personal_copy'])
        self.assertTrue(current['source_changed'])
        self.assertEqual(len([s for s in self.catalog.list() if s['name']=='master']), 1)
        with self.assertRaisesRegex(ValueError, 'source location changed'):
            self.catalog.save('master', old)
        self.assertEqual(source.read_text(), personal['body'])
        self.save(team_note='Reviewed shared version')
        self.assertFalse(self.catalog.get('master')['source_changed'])
        (self.catalog.shared_root / 'master/SKILL.md').unlink()
        self.assertEqual(self.catalog.get('master')['scope'], 'personal')
        self.assertFalse(self.catalog.get('master')['source_changed'])
        self.assertEqual(self.catalog.get('master')['guidance'], {})

    def test_shared_workflow_can_link_shared_specialists(self):
        self.shared('team-workflow')
        self.shared('team-specialist')
        self.save('team-workflow', kind='workflow', skills=['team-specialist'])
        catalog = SkillCatalog(self.catalog.root, self.root / 'no-personal-skills')
        self.assertEqual(catalog.get('team-workflow')['guidance']['skills'], ['team-specialist'])
        self.assertEqual(catalog.get('team-specialist')['scope'], 'shared')

    def test_personal_symlink_is_not_mislabeled_as_a_shared_skill(self):
        (self.personal / 'master').mkdir(parents=True)
        (self.personal / 'master/SKILL.md').write_text('Personal source')
        (self.skills / 'master/SKILL.md').unlink()
        (self.skills / 'master').rmdir()
        (self.catalog.shared_root / 'master').symlink_to(self.personal / 'master', target_is_directory=True)
        self.assertEqual(self.catalog.get('master')['scope'], 'personal')

    def test_personal_guidance_is_not_exposed_or_editable_and_old_notes_are_preserved(self):
        source = self.personal / 'personal-only/SKILL.md'
        source.parent.mkdir(parents=True)
        source.write_text('Personal source')
        self.catalog.path.parent.mkdir(parents=True)
        legacy = json.dumps({'skills': {'personal-only': {'team_note': 'Old note', 'source_scope': 'personal'}}})
        self.catalog.path.write_text(legacy)
        self.assertEqual(self.catalog.get('personal-only')['guidance'], {})
        self.assertEqual(next(s for s in self.catalog.list() if s['name']=='personal-only')['guidance'], {})
        with self.assertRaisesRegex(ValueError, 'only for shared'):
            self.save('personal-only', team_note='New note')
        self.assertEqual(self.catalog.path.read_text(), legacy)
        self.assertEqual(source.read_text(), 'Personal source')


if __name__ == '__main__':
    unittest.main()
