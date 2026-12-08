"""Workshop admission, project-bound uploads, and media reply delivery."""
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from fab_sync import workshop_mcp
from fab_sync.web.isolation import approved_tools, capability_overrides, validate_catalog
from fab_sync.app_server import AppServerError
from capability_fixture import catalog
from test_web import WebFixture


class WorkshopContractTests(unittest.TestCase):
    def test_assembly_request_is_approved_for_agents_as_a_write_tool(self):
        tool=next(t for t in workshop_mcp.tools() if t.name=='submit_assembly_request')
        self.assertFalse(tool.annotations['readOnlyHint'])
        self.assertTrue(tool.annotations['idempotentHint'])
        for job in ({'v3':True,'channel':'orchestrator'},{'v3':True,'channel':'owner','outcome_key':'fixture'}):
            allowed=approved_tools(job)
            self.assertIn(tool.name,allowed['workshop'])
            validate_catalog(catalog(*allowed,project_wait=job['channel']=='orchestrator'),allowed)

    def test_current_state_reader_is_approved_and_read_only(self):
        import runpy
        from fab_sync.workshop_contract import SCHEMAS
        reader=next(t for t in workshop_mcp.tools() if t.name=='read_workshop_state')
        self.assertTrue(reader.annotations['readOnlyHint'])
        self.assertNotIn('save_workshop_state',SCHEMAS)
        if (WORKSHOP/'contract.py').exists():
            self.assertEqual(SCHEMAS,runpy.run_path(str(WORKSHOP/'contract.py'))['SCHEMAS'])

    def test_catalog_is_exact_and_only_execution_agents_can_submit(self):
        for job in ({'v3': True, 'channel': 'orchestrator'}, {'v3': True, 'channel': 'owner', 'outcome_key': 'fixture'}):
            allowed = approved_tools(job)
            self.assertIn('workshop', allowed)
            expected = catalog(*allowed,project_wait=job['channel']=='orchestrator')
            validate_catalog(expected, allowed)
            missing = deepcopy(expected)
            next(s for s in missing['data'] if s['name'] == 'workshop')['tools'].pop('send_message')
            with self.assertRaises(AppServerError):
                validate_catalog(missing, allowed)
        for job in ({'v3': True, 'channel': 'guide'}, {'v3': True, 'channel': 'discussion'}):
            self.assertNotIn('workshop', approved_tools(job))
        with self.assertRaises(ValueError):
            capability_overrides({'workshop': approved_tools({'v3': True, 'channel': 'orchestrator'})['workshop']})

    def test_upload_is_scoped_to_project_and_origin_is_application_bound(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'project'
            root.mkdir()
            (root / 'part.stl').write_bytes(b'solid fixture')
            (Path(temporary) / 'outside.stl').write_bytes(b'outside')
            calls = []
            def request(route, data=None, **kw):
                calls.append((route, data, kw))
                if route == '/api/bootstrap': return {'token': 'fixture', 'verified_attachment_receipts': True}
                if route == '/api/files':
                    payload = kw['stream'].read()
                    return {'id': 'file', 'filename': 'part.stl', 'size': len(payload),
                            'sha256': hashlib.sha256(payload).hexdigest()}
                return {'request_id': 'saved', 'url': '/?request=saved',
                        'attachments': data['arguments']['attachment_manifest']}
            args = {'submission_id': 'one', 'title': 'Print sample', 'message': 'Please print this file.', 'attachment_paths': ['part.stl']}
            with patch.object(workshop_mcp, 'request', request):
                result = workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', args)
                self.assertEqual(result['request_id'], 'saved')
                self.assertEqual(calls[-1][1]['arguments']['file_ids'], ['file'])
                self.assertEqual(result['attachments'][0]['sha256'], hashlib.sha256(b'solid fixture').hexdigest())
                self.assertEqual(calls[-1][2]['headers']['X-Workshop-Project'], 'lamp')
                for path in ('../outside.stl', str(Path(temporary) / 'outside.stl')):
                    with self.assertRaises(ValueError):
                        workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', {**args, 'attachment_paths': [path]})

    def test_wrong_byte_receipt_does_not_queue_request(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'part.stl').write_bytes(b'actual part')
            routes = []

            def request(route, data=None, **kw):
                routes.append(route)
                if route == '/api/bootstrap':
                    return {'token': 'fixture', 'verified_attachment_receipts': True}
                kw['stream'].read()
                return {'id': 'file', 'filename': 'part.stl', 'size': 11,
                        'sha256': hashlib.sha256(b'wrong bytes').hexdigest()}

            with patch.object(workshop_mcp, 'request', request), self.assertRaisesRegex(ValueError, 'exact attachment bytes'):
                workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', {
                    'submission_id': 'one', 'title': 'Print sample', 'message': 'Print this file.',
                    'attachment_paths': ['part.stl']})
            self.assertEqual(routes, ['/api/bootstrap', '/api/files'])

    def test_legacy_service_same_request_receipt_is_read_back(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'part.stl').write_bytes(b'solid fixture')
            file = {'id': 'file', 'filename': 'part.stl', 'size': 13,
                    'sha256': hashlib.sha256(b'solid fixture').hexdigest()}
            calls = []

            def request(route, data=None, **kw):
                if route == '/api/bootstrap':
                    return {'token': 'fixture'}
                if route == '/api/files':
                    self.assertEqual(kw['stream'].read(), b'solid fixture')
                    return file
                calls.append(data['name'])
                if data['name'] == 'send_message':
                    self.assertNotIn('attachment_manifest', data['arguments'])
                    return {'request_id': 'saved', 'event_id': 8, 'status': 'queued'}
                return {'events': [{'seq': 8, 'request_id': 'saved', 'files': [file]}]}

            with patch.object(workshop_mcp, 'request', request):
                receipt = workshop_mcp.invoke('lamp', 'task', root, 'send_message', {
                    'submission_id': 'same', 'request_id': 'saved', 'message': 'Review auxiliary model.',
                    'attachment_paths': ['part.stl']})
            self.assertEqual(calls, ['send_message', 'get_updates'])
            self.assertEqual(receipt['attachments'], [file])

    def test_preflight_uses_exact_native_slice_and_retained_effective_overrides(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'part.3mf'
            slice_id = 'a' * 32
            record = root / 'bambu' / 'workspace' / 'slices' / slice_id / 'slice.json'
            record.parent.mkdir(parents=True)
            calls = []

            def request(route, data=None, **kw):
                calls.append(route)
                if route == '/api/bootstrap':
                    return {'token': 'fixture', 'verified_attachment_receipts': True}
                if route == '/api/files':
                    uploaded = kw['stream'].read()
                    return {'id': 'file', 'filename': source.name, 'size': len(uploaded),
                            'sha256': hashlib.sha256(uploaded).hexdigest()}
                return {'request_id': 'saved', 'status': 'queued', 'attachments': data['arguments']['attachment_manifest']}

            def print_args(differences, effective='4'):
                with ZipFile(source, 'w') as archive:
                    archive.writestr('[Content_Types].xml', '<Types/>')
                    archive.writestr('3D/3dmodel.model', '<model/>')
                    archive.writestr('Metadata/project_settings.config', json.dumps({
                        'wall_loops': '4', 'different_settings_to_system': differences}))
                digest = hashlib.sha256(source.read_bytes()).hexdigest()
                record.write_text(json.dumps({'slice_id': slice_id, 'source_sha256': digest, 'status': 'succeeded',
                                              'effective_settings': {'wall_loops': effective}}))
                return {'submission_id': 'one', 'title': 'Print sample', 'message': 'Print the checked revision.',
                        'attachment_paths': [source.name], 'print_preflight': [{'attachment_sha256': digest,
                            'slice_record_path': str(record), 'critical_settings': [
                                {'key': 'wall_loops', 'value': '4', 'require_preset_override': True}]}]}

            with patch.object(workshop_mcp, 'request', request):
                with self.assertRaisesRegex(ValueError, 'does not retain.*wall_loops'):
                    workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', print_args(['']))
                with self.assertRaisesRegex(ValueError, 'must agree on wall_loops=4'):
                    workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', print_args(['wall_loops'], '2'))
                self.assertNotIn('/api/call', calls)
                result = workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', print_args(['wall_loops']))
                self.assertEqual(result['status'], 'queued')

    def test_pilot_holds_missing_active_attachment_before_upload(self):
        with tempfile.TemporaryDirectory() as temporary, patch.object(workshop_mcp, 'request') as request:
            root = Path(temporary)
            (root / 'part.3mf').write_bytes(b'current model')
            (root / 'fit-card.pdf').write_bytes(b'operator setup')
            args = {'submission_id': 'one', 'request_id': 'earlier', 'message': 'Use the attached setup.',
                    'attachment_paths': ['part.3mf'], 'required_attachment_paths': ['part.3mf', 'fit-card.pdf']}
            with self.assertRaisesRegex(ValueError, 'Attach these required files.*fit-card.pdf'):
                workshop_mcp.invoke('lamp', 'task', root, 'send_message', args, recipient_pilot=True)
            with self.assertRaisesRegex(ValueError, 'Missing or unexpected tool arguments'):
                workshop_mcp.invoke('lamp', 'task', root, 'send_message', args)
            request.assert_not_called()

    def test_pilot_checks_h02_settings_and_delivers_scoped_operator_stop(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / 'H02.3mf'
            saved = {'layer_height': '0.2', 'elefant_foot_compensation': '0',
                     'brim_width': '8', 'brim_object_gap': '0', 'brim_type': 'outer_only'}
            with ZipFile(model, 'w') as archive:
                archive.writestr('[Content_Types].xml', '<Types/>')
                archive.writestr('3D/3dmodel.model', '<model/>')
                archive.writestr('Metadata/project_settings.config', json.dumps(saved))
            digest = hashlib.sha256(model.read_bytes()).hexdigest()
            slice_id = 'b' * 32
            record = root / 'bambu' / 'workspace' / 'slices' / slice_id / 'slice.json'
            record.parent.mkdir(parents=True)
            record.write_text(json.dumps({'slice_id': slice_id, 'source_sha256': digest, 'status': 'succeeded',
                                          'effective_settings': {'layer_height': '0.2'}}))
            full_effective = record.with_name('effective-settings.json')
            common_setting = {'key': 'layer_height', 'value': '0.2'}
            preflight = {'attachment_sha256': digest, 'slice_record_path': str(record.relative_to(root)),
                'critical_settings': [common_setting, {'key': 'elefant_foot_compensation', 'value': '0.00'},
                                      {'key': 'brim_width', 'value': '8'}, {'key': 'brim_object_gap', 'value': '0'},
                                      {'key': 'brim_type', 'value': 'outer_only'}]}
            checks = [{'attachment_sha256': digest, 'observations': 'Confirm the first-layer brim touches all three parts.'}]
            args = {'submission_id': 'one', 'title': 'Print sample', 'message': 'Print the affected plate.',
                    'attachment_paths': [model.name], 'required_attachment_paths': ['./' + model.name],
                    'print_preflight': [preflight], 'recipient_checks': checks}
            forwarded = []

            def request(route, data=None, **kw):
                if route == '/api/bootstrap':
                    return {'token': 'fixture', 'verified_attachment_receipts': True}
                if route == '/api/files':
                    payload = kw['stream'].read()
                    return {'id': 'file', 'filename': model.name, 'size': len(payload),
                            'sha256': hashlib.sha256(payload).hexdigest()}
                forwarded.append(data['arguments'])
                return {'request_id': 'saved', 'status': 'queued', 'attachments': data['arguments']['attachment_manifest']}

            with patch.object(workshop_mcp, 'request', request):
                full_effective.write_text(json.dumps({**saved, 'elefant_foot_compensation': '0.15'}))
                with self.assertRaisesRegex(ValueError, 'must agree on elefant_foot_compensation=0.00'):
                    workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', args, recipient_pilot=True)
                self.assertEqual(forwarded, [])
                full_effective.write_text(json.dumps(saved))
                result = workshop_mcp.invoke('lamp', 'task', root, 'submit_print_request', args, recipient_pilot=True)

            self.assertEqual(result['status'], 'queued')
            self.assertEqual(result['recipient_check_status'], 'included_in_operator_instructions')
            self.assertEqual(forwarded[0]['print_preflight'], [{**preflight, 'critical_settings': [common_setting]}])
            self.assertNotIn('required_attachment_paths', forwarded[0])
            self.assertNotIn('recipient_checks', forwarded[0])
            self.assertIn('reopen and freshly slice', forwarded[0]['message'])
            self.assertIn('For H02.3mf', forwarded[0]['message'])
            self.assertIn('elephant-foot compensation 0.00 mm', forwarded[0]['message'])
            self.assertIn('first-layer brim touches all three parts', forwarded[0]['message'])
            self.assertIn('Hold any plate whose settings or preview differ', forwarded[0]['message'])

    def test_pilot_readback_cannot_use_a_different_slice_or_nonreplacement_message(self):
        args = {'print_preflight': [{'attachment_sha256': 'a'*64, 'critical_settings': []}]}
        check = {'attachment_sha256': 'b'*64, 'observations': 'Check support.'}
        with self.assertRaisesRegex(ValueError, 'distinct attached 3MF and its exact print_preflight'):
            workshop_mcp.prepare_recipient_checks('submit_print_request', args, Path('/tmp'), [], [], [check])
        check['attachment_sha256'] = 'a'*64
        with self.assertRaisesRegex(ValueError, 'versioned replacement package'):
            workshop_mcp.prepare_recipient_checks('send_message', args, Path('/tmp'), [], [], [check])

    def test_pilot_keeps_recipient_check_filename_unambiguous(self):
        checked = 'a' * 64
        files = [(Path('checked/H02.3mf'), {'sha256': checked}), (Path('other/h02.3mf'), {'sha256': 'b' * 64})]
        preflight = [{'attachment_sha256': checked, 'critical_settings': []}]
        checks = [{'attachment_sha256': checked, 'observations': 'Confirm layer one.'}]
        with self.assertRaisesRegex(ValueError, 'unique attachment filename.*H02.3mf'):
            workshop_mcp.recipient_instructions(checks, preflight, files)


WORKSHOP = Path(__file__).resolve().parents[2] / 'fabsync_physical_workshop'


@unittest.skipUnless((WORKSHOP / 'server.py').is_file(), 'Standalone workshop installation is not present')
class WorkshopDeliveryTests(WebFixture):
    def test_real_http_media_roundtrip_retry_and_paused_intake(self):
        self.roundtrip('send_message')

    def test_assembly_instructions_and_media_return_use_normal_project_intake(self):
        self.roundtrip('submit_assembly_request')

    def test_operator_initiated_media_roundtrip_retry_and_paused_intake(self):
        self.roundtrip(None)

    def roundtrip(self,request_tool):
        sys.path.insert(0, str(WORKSHOP))
        self.addCleanup(lambda: sys.path.remove(str(WORKSHOP)))
        from server import WorkshopServer
        from relay import flush
        from fab_sync.web.outcome_runtime import OutcomeRuntime
        from fab_sync.web.server import WebServer
        runtime = OutcomeRuntime(self.workspace, lambda *a: self.fail('No model should run in this test'))
        self.addCleanup(runtime.close)
        runtime.pause_project('lamp')
        fab = WebServer(('127.0.0.1', 0), self.workspace, runtime)
        self.addCleanup(fab.server_close)
        threading.Thread(target=fab.serve_forever, daemon=True).start()
        self.addCleanup(fab.shutdown)
        server = WorkshopServer(('127.0.0.1', 0), self.base / 'workshop', f'http://127.0.0.1:{fab.server_address[1]}')
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        address = server.server_address
        lookup = patch.object(workshop_mcp, 'ADDRESS', address)
        lookup.start()
        self.addCleanup(lookup.stop)
        args = {'submission_id': 'readiness', 'title': 'Check material', 'message': 'Identify the gray PETG.'}
        if request_tool=='submit_assembly_request':
            instructions=self.project/'assembly-instructions.txt'
            instructions.write_text('Join parts A and B with two M3 screws. Check alignment and return a photo.')
            args.update(title='Assemble parts A and B',message='Assemble the two supplied parts using the attached instructions.',
                attachment_paths=['assembly-instructions.txt'])
        if request_tool:
            saved = workshop_mcp.invoke('lamp', 'task', self.project, request_tool, args, address=address)
            self.assertEqual(saved, workshop_mcp.invoke('lamp', 'task', self.project, request_tool, args, address=address))
            incoming=server.store.get(saved['request_id'],'lamp')
            self.assertEqual(incoming['kind'],'assembly' if request_tool=='submit_assembly_request' else 'inquiry')
            if request_tool=='submit_assembly_request':
                attached=incoming['messages'][0]['files']
                self.assertEqual(len(attached),1)
                self.assertEqual(Path(attached[0]['path']).read_bytes(),instructions.read_bytes())
        file_ids = []
        for filename, content in [('photo.png', b'\x89PNG\r\n\x1a\nfixture'), ('clip.mp4', b'fixture-video'), ('notes.txt', b'Plain text evidence')]:
            import io
            file = workshop_mcp.request('/api/files', headers={'X-Workshop-Token': server.token, 'X-Workshop-Project': 'lamp',
                'X-Workshop-Filename': filename, 'Content-Type': 'application/octet-stream', 'Content-Length': str(len(content))},
                stream=io.BytesIO(content), address=address)
            file_ids.append(file['id'])
        reply = {'submission_id': 'reply', 'message': 'Found the gray PETG. See photos and clip.', 'file_ids': file_ids}
        if request_tool:
            server.store.message(saved['request_id'], {**reply, 'status': 'completed'}, operator=True)
        else:
            saved = server.call('send_project_message', {**reply, 'project_slug': 'lamp', 'title': 'PETG on hand'},
                                {}, operator=True, internal=True)
            self.assertEqual(server.store.get(saved['request_id'])['kind'], 'workshop_message')
        # First delivery reached intake but the acknowledgment was lost. Retry must not duplicate anything.
        import relay
        original = relay.FabSync.deliver
        def lost_receipt(client, event):
            original(client, event)
            raise OSError('Simulated lost acknowledgment')
        with patch.object(relay.FabSync, 'deliver', lost_receipt):
            flush(server)
        record = server.store.get(saved['request_id'])
        self.assertIsNone(record['delivery'][0]['receipt'])
        self.assertIn('lost acknowledgment', record['delivery'][0]['error'])
        with server.store.connect() as c:
            c.execute('UPDATE outbox SET retry_at=0')
        flush(server)
        state = self.workspace.snapshot('lamp')
        self.assertEqual(len(state['documents']), 3)
        self.assertEqual(len(state['jobs']), 1)
        self.assertEqual(state['jobs'][0]['status'], 'held')
        self.assertEqual(len(state['jobs'][0]['input_attachments']), 3)
        self.assertEqual(state['jobs'][0]['trigger'], 'workshop_reply')
        if not request_tool:
            self.assertEqual(state['project_control']['last_action'], 'pause')
            self.assertIn('Workshop message — PETG on hand', state['jobs'][0]['prompt'])
            self.assertIsNone(state['jobs'][0]['outcome_key'])
        self.assertIsNotNone(server.store.get(saved['request_id'])['delivery'][0]['receipt'])
        flush(server)
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']), 1)
