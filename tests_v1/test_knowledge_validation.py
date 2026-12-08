import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class PortableKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(__file__).resolve().parents[1]
        self.copy = Path(self.temp.name) / 'fabsync'
        shutil.copytree(self.repo / 'knowledge', self.copy / 'knowledge')

    def validate(self):
        report = self.copy / 'report.json'
        env = dict(os.environ, PYTHONPATH=str(self.repo / 'src'))
        result = subprocess.run(
            [sys.executable, str(self.copy / 'knowledge/validate.py'),
             '--output', str(report)],
            cwd=self.copy, env=env, capture_output=True, text=True,
        )
        self.assertTrue(report.is_file(), result.stderr)
        return result.returncode, json.loads(report.read_text())

    def test_library_remains_valid_on_a_machine_without_project_folders(self):
        code, report = self.validate()
        self.assertEqual(code, 0, report['errors'])
        self.assertTrue(report['unavailable_originals'])
        self.assertGreater(report['checks']['source_snapshots'], 0)

    def test_cross_project_reference_cannot_resolve_by_source_name_alone(self):
        path = self.copy / 'knowledge/lessons/FS-L-DL-001.json'
        lesson = json.loads(path.read_text())
        projects = json.loads((self.copy / 'knowledge/projects.json').read_text())['projects']
        wrong_project = next(p['project_id'] for p in projects if p['slug'] == 'magsafe-bonsai')
        lesson['source_references'][0]['project_id'] = wrong_project
        path.write_text(json.dumps(lesson))
        code, report = self.validate()
        self.assertEqual(code, 1)
        self.assertTrue(any('unknown qualified source' in error for error in report['errors']))


if __name__ == '__main__':
    unittest.main()
