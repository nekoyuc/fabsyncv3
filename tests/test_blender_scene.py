"""Scene boundary, partial-result and publication regressions without model calls."""
from pathlib import Path
import json
import os
import struct
import tempfile
import unittest
import zlib
from unittest.mock import patch

from fab_sync import blender_scene as scene
from fab_sync.capability_sandbox import sandbox_command


def png(width=16, height=16):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress((b'\0' + b'\xff\0\0\xff' * width) * height)) + chunk(b'IEND', b''))


class BlenderSceneTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'owner'
        self.root.mkdir()

    def test_owner_inputs_reject_escape_symlink_parents_and_special_files(self):
        outside = self.root.parent / 'outside'
        outside.mkdir()
        (outside / 'scene.blend').write_bytes(b'BLENDER-v502 fixture')
        (self.root / 'link').symlink_to(outside, target_is_directory=True)
        (self.root / 'file.blend').symlink_to(outside / 'scene.blend')
        os.mkfifo(self.root / 'pipe.blend')
        for path in ['../outside/scene.blend', str(outside / 'scene.blend'),
                     'link/scene.blend', 'file.blend', 'pipe.blend']:
            with self.subTest(path=path), self.assertRaises((ValueError, OSError)):
                scene._owner_file(self.root, path, '.blend')
        self.assertEqual((outside / 'scene.blend').read_bytes(), b'BLENDER-v502 fixture')

    def test_inputs_are_bounded_before_reading(self):
        path = self.root / 'large.blend'
        with path.open('wb') as stream:
            stream.truncate(scene.MAX_FILE + 1)
        with self.assertRaisesRegex(ValueError, 'bounded'):
            scene._owner_file(self.root, 'large.blend', '.blend')

    def test_png_requires_complete_structure_and_bounded_dimensions(self):
        self.assertEqual(scene._png(png()), (16, 16))
        for data in [png()[:-1], b'not PNG', png(width=1921), png(height=1081)]:
            with self.subTest(size=len(data)), self.assertRaises(ValueError):
                scene._png(data)

    def test_invalid_render_operations_never_start_blender(self):
        args = {'scene_path': 'scene.blend', 'output_name': 'preview'}
        for extra in [{'samples': 33}, {'width': 1921}, {'frame_end': 241},
                      {'fps': True}, {'engine': 'arbitrary'}, {'python_code': 'untrusted'}]:
            with self.subTest(extra=extra), patch.object(scene, '_blender') as worker:
                with self.assertRaises(ValueError):
                    scene.render_scene({**args, **extra}, output_root=self.root)
                worker.assert_not_called()

    def test_partial_render_preserves_complete_frames_with_explicit_remainder(self):
        (self.root / 'scene.blend').write_bytes(b'BLENDER-v502 fixture')
        def render(work, script, **options):
            (work / 'frame-000001.png').write_bytes(png())
            return {'exit_code': -9, 'timed_out': True, 'elapsed_seconds': 180, 'diagnostic': 'fixture timeout'}
        with patch.object(scene, '_blender', side_effect=render):
            result = scene.render_scene({'scene_path': 'scene.blend', 'output_name': 'test',
                'frame_end': 3, 'width': 16, 'height': 16}, output_root=self.root)
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['frame_numbers'], [1])
        self.assertEqual(result['remaining_frames'], [2, 3])
        self.assertEqual(Path(result['frame_paths'][0]).read_bytes(), png())
        self.assertFalse(json.loads(Path(result['metadata_path']).read_text())['complete'])

    def test_scene_revision_publishes_new_files_without_overwriting_source(self):
        source = self.root / 'original.blend'
        source.write_bytes(b'BLENDER-v502 original')
        def create(work, script, **options):
            self.assertEqual((work / 'input.blend').read_bytes(), source.read_bytes())
            self.assertIn('use_scripts=False', script)
            (work / 'scene.blend').write_bytes(b'BLENDER-v502 revised')
            (work / 'scene.json').write_text('{"objects":[]}')
            return {'exit_code': 0, 'timed_out': False, 'elapsed_seconds': 1, 'diagnostic': ''}
        with patch.object(scene, '_blender', side_effect=create):
            result = scene.create_scene({'scene_name': 'scene', 'description': 'Revision',
                'python_code': 'pass', 'source_scene': str(source)}, output_root=self.root)
        self.assertEqual(source.read_bytes(), b'BLENDER-v502 original')
        self.assertEqual(Path(result['scene_path']).read_bytes(), b'BLENDER-v502 revised')
        self.assertEqual(Path(result['source_path']).read_text(), 'pass')

    def test_video_rejects_different_dimensions_and_arbitrary_input_directories(self):
        (self.root / 'a.png').write_bytes(png())
        (self.root / 'b.png').write_bytes(png(width=17))
        with patch.object(scene, '_run') as worker:
            with self.assertRaisesRegex(ValueError, 'matching dimensions'):
                scene.encode_video({'frame_paths': ['a.png', 'b.png'], 'output_name': 'bad'}, output_root=self.root)
            worker.assert_not_called()
        with self.assertRaises(ValueError):
            scene.encode_video({'frame_paths': ['../a.png', '../b.png'], 'output_name': 'bad'}, output_root=self.root)

    def test_blender_resource_profile_is_separate_from_web_default(self):
        original = sandbox_command(['/bin/true'])
        constrained = sandbox_command(['/bin/true'], profile='blender')
        self.assertNotIn('RLIMIT_AS', original[-2])
        self.assertIn('8589934592', constrained[-2])
        self.assertIn('134217728', constrained[-2])
        with self.assertRaises(ValueError):
            sandbox_command(['/bin/true'], profile='unknown')


if __name__ == '__main__':
    unittest.main()
