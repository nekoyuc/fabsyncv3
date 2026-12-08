"""Owner revision/package workflow through MCP, the Results store and actual Blender."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZipFile

from fab_sync.blender_packages import BlenderPackages, validate_reference
from fab_sync.blender_scene import _blender, _success
from fab_sync.web.communications import reference_versions
from fab_sync.web.isolation import approved_tools, capability_overrides
from fab_sync.web.server import WebServer
from fab_sync.web.v3_results import publish, stale_reason
from fab_sync.web.workspace import Workspace
from fab_sync.workshop_mcp import invoke
from framework_fixture import aligned_fixture
from test_web import WebFixture


class PackageFixture(WebFixture):
    def setUp(self):
        super().setUp()
        self.owner = self.project / 'artifacts/outcomes/design'
        self.owner.mkdir(parents=True)
        self.packages = BlenderPackages(self.workspace, 'lamp', self.owner)

    def scene(self, name, body):
        p = self.owner / name
        p.write_bytes(body)
        return p

    def retain_fixture(self, path, expected=None):
        def inspect(work, scenes, deadline):
            return {s: {'paths': [], 'unsupported': []} for s in scenes}
        with patch('fab_sync.blender_packages._inspect', side_effect=inspect):
            return self.packages.retain('lamp', str(path), expected)

    def result(self, reference, title):
        data = {'title': title, 'summary': 'Saved editable scene', 'outcome_keys': ['design'],
                'references': [reference], 'criteria': [{'criterion': 'Digital result', 'assessment': 'provisional',
                                                        'finding': 'Native project saved.', 'references': []}]}
        return self.workspace.mutate('lamp', lambda s: publish(
            s, data, {'id': 'coordinator', 'channel': 'orchestrator'}, self.project))

    def add_outcome(self):
        def prepare(state):
            aligned_fixture(state)
            state['requirements'][0]['status'] = 'accepted'
        self.workspace.mutate('lamp', prepare)
        self.workspace.action('lamp', 'outcome.create', {'key': 'design', 'title': 'Design',
            'purpose': 'Deliver an inspectable editable scene.', 'success_criteria': 'Retain exact scene',
            'owner': 'Design owner', 'tags': ['Design'], 'goal_ids': ['g1'], 'requirement_ids': ['R1']})


class BlenderPackageTests(PackageFixture):
    def test_internal_reuse_revision_successor_and_exact_published_download(self):
        self.add_outcome()
        original = self.scene('first.blend', b'fixture revision one')
        v1 = self.retain_fixture(original)
        own_count = len(list(self.project.rglob('*.blend')))
        ids = [v1['revision_id']]
        internal = self.packages.package('engineering', 'internal', ids)
        sibling = self.project / 'artifacts/outcomes/peer'
        sibling.mkdir()
        peer = BlenderPackages(self.workspace, 'lamp', sibling)
        self.assertEqual(peer.get(revision_id=ids[0]), v1)
        other = peer.package('peer-review', 'internal', ids)
        self.assertEqual(internal['revisions'], other['revisions'])
        self.assertEqual(len(list(self.project.rglob('*.blend'))), own_count)
        self.assertEqual(self.packages.package('engineering', 'internal', ids), internal)
        self.assertEqual(self.result(v1['reference'], 'Initial review'), self.result(v1['reference'], 'Initial review'))
        result = self.result(v1['reference'], 'Initial review')
        pin = result['pinned_evidence'][0]
        newer = self.scene('second.blend', b'fixture revision two')
        v2 = self.retain_fixture(newer, ids[0])
        self.assertNotEqual(v2['file_key'], v1['file_key'])
        self.assertEqual(self.retain_fixture(original), v1)  # retry after the successor exists
        restarted = Workspace(self.repo)
        self.assertEqual(BlenderPackages(restarted, 'lamp', self.owner).get(model='lamp'), v2)
        self.assertEqual(stale_reason(restarted.snapshot('lamp'), result, self.project), '')
        with WebServer(('127.0.0.1', 0), restarted) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                root = f'http://127.0.0.1:{server.server_port}/api/projects/lamp'
                with urlopen(f'{root}/file-references/{v1["file_key"]}', timeout=5) as response:
                    self.assertEqual(json.load(response)['target'], v1['scene']['path'])
                for path in (pin['file_path'], pin['archived_path']):
                    query = urlencode({'path': path, 'sha256': pin['sha256']})
                    with urlopen(f'{root}/file?{query}', timeout=5) as response:
                        self.assertEqual(response.read(), b'fixture revision one')
                with urlopen(f'http://127.0.0.1:{server.server_port}'+v1['current_url'], timeout=5) as response:
                    self.assertEqual(response.read(), b'fixture revision two')
            finally:
                server.shutdown()
                thread.join(timeout=5)

    def test_conflict_changed_pin_and_interrupted_or_concurrent_package_retry(self):
        self.add_outcome()
        original = self.scene('first.blend', b'fixture revision one')
        v1 = self.retain_fixture(original)
        ids = [v1['revision_id']]
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda _: self.packages.package('shared', 'internal', ids), range(5)))
        self.assertTrue(all(item == results[0] for item in results))
        internal = results[0]
        completed = self.result(internal['reference'], 'Internal evidence')
        folder = (self.project / internal['package_path']).parent
        def interrupted(work, target, data, pins):
            target.write_bytes(b'partial archive')
            raise OSError('worker interrupted before package verification')
        with patch.object(self.packages, '_export', side_effect=interrupted):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                self.packages.package('delivery', 'standalone', ids)
        self.assertEqual([p.suffix for p in folder.iterdir()], ['.json'])
        self.assertEqual(stale_reason(self.workspace.snapshot('lamp'), completed, self.project), '')
        with self.assertRaisesRegex(ValueError, 'current Blender revision changed'):
            self.retain_fixture(self.scene('new.blend', b'other'))
        original.write_bytes(b'a different scene')
        for action in (lambda: self.packages.package('shared','internal',ids),
                       lambda: self.packages.get(revision_id=ids[0]),
                       lambda: self.result(internal['reference'], 'Changed child evidence'),
                       lambda: reference_versions({}, [internal['reference']], self.project)):
            with self.assertRaisesRegex(ValueError, 'Pinned Blender file changed: .*first.blend'):
                action()
        self.assertIn('unavailable', stale_reason(self.workspace.snapshot('lamp'), completed, self.project))
        self.assertEqual((self.project / completed['pinned_evidence'][0]['archived_path']).read_bytes(),
                         (self.project / internal['package_path']).read_bytes())
        original.write_bytes(b'fixture revision one')
        self.assertEqual(self.packages.package('shared', 'internal', ids), internal)


@unittest.skipUnless(os.environ.get('FABSYNC_RUN_SANDBOX_TESTS') == '1', 'Explicit real Blender worker check.')
class BlenderPackageWorkerTests(PackageFixture):
    def mcp(self, *calls):
        job = {'v3': True, 'channel': 'owner', 'outcome_key': 'design'}
        allowed = {'fabsync_blender': approved_tools(job)['fabsync_blender']}
        override = capability_overrides(allowed, self.owner, {'slug': 'lamp', 'project_path': str(self.project),
                                                              'knowledge_root': str(self.repo)})
        command = [override['mcp_servers.fabsync_blender.command'], *override['mcp_servers.fabsync_blender.args']]
        inputs = [json.dumps({'jsonrpc': '2.0', 'id': i, 'method': 'tools/call',
                              'params': {'name': name, 'arguments': arguments}})
                  for i,(name,arguments) in enumerate(calls,1)]
        completed = subprocess.run(command, input='\n'.join(inputs)+'\n', capture_output=True,
                                   text=True, check=True, timeout=90)
        return [json.loads(line)['result'] for line in completed.stdout.splitlines()]

    def make_native_scene(self):
        _success(_blender(self.owner, """import bpy
from pathlib import Path
root=Path('/work/source')
(root/'parts').mkdir(parents=True)
(root/'textures').mkdir()
bpy.ops.mesh.primitive_cube_add()
bpy.context.object.name='Linked Component'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'parts/component.blend'))
bpy.ops.wm.read_factory_settings(use_empty=True)
with bpy.data.libraries.load(str(root/'parts/component.blend'),link=True) as (source, target):
    target.objects=['Linked Component']
bpy.context.collection.objects.link(target.objects[0])
for lib in bpy.data.libraries:lib.filepath='//parts/component.blend'
texture=bpy.data.images.new('Write',width=4,height=4)
texture.filepath_raw=str(root/'textures/check.png')
texture.file_format='PNG'
texture.save()
bpy.data.images.remove(texture)
image=bpy.data.images.load(str(root/'textures/check.png'))
image.filepath='//textures/check.png'
image.use_fake_user=True
bpy.ops.wm.save_as_mainfile(filepath=str(root/'scene.blend'),relative_remap=False)
"""))
        return self.owner / 'source/scene.blend'

    def test_mcp_exports_linked_scene_and_textures_that_reopen_away_from_source(self):
        original = self.make_native_scene()
        texture = original.parent / 'textures/check.png'
        image = texture.read_bytes()
        texture.unlink()
        args = {'model':'fixture', 'scene_path':str(original), 'expected_revision':None}
        result, = self.mcp(('retain_revision', args))
        self.assertTrue(result['isError'], result)
        self.assertIn('check.png', str(result))
        texture.write_bytes(image)
        result, = self.mcp(('retain_revision', args))
        self.assertFalse(result.get('isError'), result)
        revision = result['structuredContent']
        self.assertTrue(revision['file_key'].startswith('MODEL-'))
        self.assertEqual({Path(d['path']).name for d in revision['dependencies']}, {'component.blend','check.png'})
        ids = [revision['revision_id']]
        internal, portable = self.mcp(
            ('package_revisions', {'name':'peer','mode':'internal','revision_ids':ids}),
            ('package_revisions', {'name':'workshop','mode':'standalone','revision_ids':ids}))
        self.assertFalse(internal.get('isError'), internal)
        self.assertFalse(portable.get('isError'), portable)
        archive = self.project / portable['structuredContent']['package_path']
        validate_reference(self.project, archive)
        request = {'submission_id':'fixture-delivery', 'message':'Review the editable assembly scene.'}
        def recipient(route, payload=None, *, stream=None, **kwargs):
            if route == '/api/bootstrap':
                return {'token':'fixture','verified_attachment_receipts':True}
            if route == '/api/files':
                delivered = stream.read()
                self.assertEqual(delivered, archive.read_bytes())
                return {'id':'fixture-file','filename':archive.name,'size':len(delivered),
                        'sha256':hashlib.sha256(delivered).hexdigest()}
            self.assertEqual(route,'/api/call')
            return {'request_id':'fixture','attachments':payload['arguments']['attachment_manifest']}
        with patch('fab_sync.workshop_mcp.request', side_effect=recipient) as transport:
            with self.assertRaisesRegex(ValueError,'standalone Blender ZIP'):
                invoke('lamp','owner',self.project,'send_message',
                       {**request,'title':'Assembly review','attachment_paths':[internal['structuredContent']['package_path']]})
            transport.assert_not_called()
            receipt = invoke('lamp','owner',self.project,'send_message',
                             {**request,'title':'Assembly review','attachment_paths':[str(archive)]})
            self.assertEqual(receipt['attachments'][0]['filename'],archive.name)
        with tempfile.TemporaryDirectory() as recipient:
            work = Path(recipient)
            with ZipFile(archive) as zip_file:
                self.assertEqual(len(zip_file.namelist()), 4)
                zip_file.extractall(work)
            path = '/work/'+revision['scene']['path']
            _success(_blender(work, f"""import bpy, pathlib
bpy.ops.wm.open_mainfile(filepath={path!r},use_scripts=False)
obj=bpy.data.objects['Linked Component']
assert obj.library and len(obj.data.vertices)==8
texture=next(im for im in bpy.data.images if im.filepath.endswith('check.png'))
assert pathlib.Path(bpy.path.abspath(texture.filepath)).exists()
assert len(texture.pixels)==64
"""))
        texture.write_bytes(b'changed fixture')
        self.assertEqual(self.packages.package('workshop','standalone',ids), portable['structuredContent'])
        with self.assertRaisesRegex(ValueError,'check.png'):
            self.packages.package('handoff','standalone',ids)
