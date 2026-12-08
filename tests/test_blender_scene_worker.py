"""Actual native scene, revision, render and video artifacts in the OS worker."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import tempfile
import unittest

from fab_sync.blender_scene import create_scene, render_scene, encode_video

SCENE_CODE = '''import math,pathlib,socket,resource
assert not pathlib.Path('/home/yucblob').exists()
assert all(name=='lo' for _,name in socket.if_nameindex())
assert resource.getrlimit(resource.RLIMIT_AS)==(8589934592,8589934592)
assert resource.getrlimit(resource.RLIMIT_FSIZE)==(134217728,134217728)
bpy.ops.mesh.primitive_cube_add(size=2)
cube=bpy.context.object
cube.rotation_euler.z=0
cube.keyframe_insert(data_path='rotation_euler',frame=1)
cube.rotation_euler.z=math.pi/2
cube.keyframe_insert(data_path='rotation_euler',frame=4)
bpy.ops.object.camera_add(location=(5,-7,5))
camera=bpy.context.object
camera.rotation_euler=(-camera.location).to_track_quat('-Z','Y').to_euler()
bpy.context.scene.camera=camera
bpy.ops.object.light_add(type='AREA',location=(2,-4,6))
bpy.context.object.data.energy=700
bpy.context.object.data.shape='DISK'
bpy.context.object.data.size=5
bpy.context.scene.world.color=(0.1,0.1,0.1)
bpy.context.scene.frame_start=1
bpy.context.scene.frame_end=4
'''


@unittest.skipUnless(os.environ.get('FABSYNC_RUN_SANDBOX_TESTS') == '1', 'Explicit real Blender worker check.')
class BlenderSceneWorkerTests(unittest.TestCase):
    def test_editable_scene_revision_png_animation_and_actual_mp4(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            created = create_scene({'scene_name': 'cube', 'description': 'Native artifact verification',
                                    'python_code': SCENE_CODE}, output_root=root)
            source = Path(created['scene_path'])
            self.assertTrue(source.read_bytes().startswith(b'BLENDER'))
            original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
            revised = create_scene({'scene_name': 'revision', 'description': 'Native revision',
                'source_scene': str(source), 'python_code': "bpy.data.objects['Cube'].scale.z=1.2"}, output_root=root)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original_hash)
            rendered = render_scene({'scene_path': revised['scene_path'], 'output_name': 'frames',
                'frame_start': 1, 'frame_end': 4, 'width': 64, 'height': 64, 'samples': 1}, output_root=root)
            self.assertEqual(rendered['status'], 'completed', rendered)
            self.assertEqual(rendered['frame_numbers'], [1, 2, 3, 4])
            self.assertEqual(rendered['effective_settings']['samples'], 1)
            self.assertEqual(rendered['effective_settings']['render_threads'], 4)
            self.assertEqual(rendered['effective_settings']['address_space_limit'], [8589934592, 8589934592])
            self.assertEqual(rendered['effective_settings']['file_size_limit'], [134217728, 134217728])
            self.assertFalse(rendered['effective_settings']['embedded_python_enabled'])
            video = encode_video({'frame_paths': rendered['frame_paths'], 'output_name': 'animation', 'fps': 4}, output_root=root)
            self.assertTrue(Path(video['video_path']).read_bytes()[4:8] == b'ftyp')
            process = subprocess.run(['/usr/bin/ffprobe', '-v', 'error', '-show_streams', '-of', 'json', video['video_path']],
                                     capture_output=True, text=True, timeout=10, check=True)
            stream = json.loads(process.stdout)['streams'][0]
            self.assertEqual((stream['width'], stream['height']), (64, 64))
            self.assertEqual(stream['nb_frames'], '4')
            self.assertEqual(stream['codec_name'], 'h264')


if __name__ == '__main__':
    unittest.main()
