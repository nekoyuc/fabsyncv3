"""Application-bound workshop MCP adapter; only project files may be submitted."""
import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fab_sync.mcp_protocol import Tool, serve
from fab_sync.workshop_contract import DESCRIPTIONS, PILOT_SCHEMAS, PILOT_SETTING_LABELS, SCHEMAS, validate

ADDRESS = ('127.0.0.1', 8778)
FILE_FIELDS = ('id', 'filename', 'size', 'sha256')
MIB = 1024 * 1024


class AttachmentStream:
    """Hash the bytes the HTTP connection actually reads, bounded to Content-Length."""

    def __init__(self, stream, size):
        self.stream = stream
        self.remaining = size
        self.hash = hashlib.sha256()

    def read(self, count=-1):
        count = self.remaining if count < 0 else min(count, self.remaining)
        chunk = self.stream.read(count)
        self.remaining -= len(chunk)
        self.hash.update(chunk)
        return chunk


def project_file(root, source):
    path = (root / source).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('Workshop attachments and digital evidence must be files inside this project')
    return path


def file_signature(stream):
    st = os.fstat(stream.fileno())
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def upload_attachment(path, headers, address):
    with path.open('rb') as stream:
        signature = file_signature(stream)
        size = signature[2]
        if not 0 < size <= 512 * MIB:
            raise ValueError('Workshop files must be nonempty and at most 512 MB')
        outgoing = AttachmentStream(stream, size)
        saved = request('/api/files', headers={**headers, 'Content-Type': 'application/octet-stream',
            'Content-Length': str(size), 'X-Workshop-Filename': quote(path.name, safe='')},
            stream=outgoing, address=address)
        digest = outgoing.hash.hexdigest()
        if (outgoing.remaining or signature != file_signature(stream) or not saved.get('id')
                or (saved.get('filename'), saved.get('size'), saved.get('sha256')) != (path.name, size, digest)):
            raise ValueError('Workshop upload did not confirm the exact attachment bytes: ' + path.name)
        return {**{key: saved[key] for key in FILE_FIELDS}, 'sha256': digest}


def setting_text(value):
    if isinstance(value, list):
        return ';'.join(setting_text(item) for item in value)
    if isinstance(value, bool):
        return str(int(value))
    return str(value)


def setting_matches(key, actual, expected):
    value = setting_text(actual)
    if PILOT_SETTING_LABELS.get(key, ('', ''))[1] == ' mm':
        try:
            number, target = Decimal(value), Decimal(expected)
        except InvalidOperation:
            return False
        return number.is_finite() and target.is_finite() and number == target
    return value == expected


def pilot_effective_settings(root, record_path):
    try:
        path = project_file(root, record_path.with_name('effective-settings.json'))
        if path.parent != record_path.parent or path.stat().st_size > 2 * MIB:
            raise ValueError('Use the effective settings saved with this exact Bambu slice.')
        settings = json.loads(path.read_text())
        if not isinstance(settings, dict):
            raise ValueError('The effective settings must be an object.')
        return settings
    except (OSError, ValueError) as exc:
        raise ValueError('Use the effective-settings.json saved with this exact Bambu slice.') from exc


def validate_print_preflight(root, preflight, uploaded):
    files = {item['sha256']: path for path, item in uploaded if path.suffix.lower() == '.3mf'}
    checked = set()
    for entry in preflight:
        digest = entry['attachment_sha256']
        if digest in checked or digest not in files:
            raise ValueError('Bind each print preflight to one distinct attached 3MF hash.')
        checked.add(digest)
        path = project_file(root, entry['slice_record_path'])
        if (path.name != 'slice.json' or path.parent.parent.name != 'slices'
                or path.parent.parent.parent.name != 'workspace'
                or path.parent.parent.parent.parent.name != 'bambu'
                or not re.fullmatch(r'[a-f0-9]{32}', path.parent.name) or path.stat().st_size > 2 * MIB):
            raise ValueError('Use the saved record_path from the exact Bambu Studio slice.')
        record = json.loads(path.read_text())
        if (not isinstance(record, dict) or record.get('status') != 'succeeded' or record.get('slice_id') != path.parent.name
                or digest not in (record.get('sha256'), record.get('source_sha256'))):
            raise ValueError('The saved Bambu slice does not match this exact attached 3MF.')
        try:
            with files[digest].open('rb') as stream:
                signature = file_signature(stream)
                contents = AttachmentStream(stream, signature[2])
                while contents.read(MIB):
                    pass
                if contents.remaining or contents.hash.hexdigest() != digest:
                    raise ValueError('The attached 3MF changed after transfer.')
                with ZipFile(stream) as archive:
                    member = archive.getinfo('Metadata/project_settings.config')
                    members = archive.namelist()
                    if (member.file_size > 2 * MIB or '[Content_Types].xml' not in members
                            or not any(name.startswith('3D/') and name.endswith('.model') for name in members)):
                        raise ValueError('Use the editable or sliced Bambu project archive.')
                    saved = json.loads(archive.read(member))
                if file_signature(stream) != signature:
                    raise ValueError('The attached 3MF changed during preflight.')
        except (BadZipFile, KeyError, UnicodeError) as exc:
            raise ValueError('The attached 3MF cannot reopen as a Bambu project.') from exc
        effective = record.get('effective_settings', {})
        if not isinstance(effective, dict) or not isinstance(saved, dict):
            raise ValueError('The saved 3MF and Bambu slice must include their settings.')
        settings = entry['critical_settings']
        if len({setting['key'] for setting in settings}) != len(settings):
            raise ValueError('State each critical print setting once.')
        pilot_settings = (pilot_effective_settings(root, path)
                          if any(setting['key'] in PILOT_SETTING_LABELS for setting in settings) else {})
        for setting in settings:
            key, expected = setting['key'], setting['value']
            effective_values = pilot_settings if key in PILOT_SETTING_LABELS else effective
            if any(key not in item or not setting_matches(key, item[key], expected) for item in (saved, effective_values)):
                raise ValueError('The attached project and its effective slice must agree on ' + key + '=' + expected + '.')
            if setting.get('require_preset_override'):
                differences = saved.get('different_settings_to_system', [])
                process_diff = differences[0].split(';') if isinstance(differences, list) and differences and isinstance(differences[0], str) else []
                if key not in process_diff:
                    raise ValueError('The 3MF does not retain the required process preset override for ' + key + '.')


def prepare_recipient_checks(name, args, root, paths, required, checks):
    missing = []
    for source in required:
        path = (root / source).resolve()
        if not path.is_relative_to(root):
            raise ValueError('Workshop attachments and digital evidence must be files inside this project')
        if path not in paths:
            missing.append(source)
    if missing:
        raise ValueError('Attach these required files on this active request: ' + ', '.join(missing))
    preflight = args.get('print_preflight', [])
    hashes = {entry['attachment_sha256'] for entry in preflight}
    check_hashes = {check['attachment_sha256'] for check in checks}
    if len(check_hashes) != len(checks) or not check_hashes <= hashes:
        raise ValueError('Bind each recipient check to a distinct attached 3MF and its exact print_preflight.')
    if checks and name == 'send_message' and ('request_id' not in args or 'replace_package_version' not in args):
        raise ValueError('Use recipient checks on a new print request or a versioned replacement package.')
    base_preflight = []
    for entry in preflight:
        settings = entry['critical_settings']
        common = [setting for setting in settings if setting['key'] not in PILOT_SETTING_LABELS]
        if len(common) != len(settings):
            if entry['attachment_sha256'] not in check_hashes:
                raise ValueError('Include a recipient check for each print with pilot-only settings.')
            if not common:
                raise ValueError('Keep at least one standard critical setting in each print_preflight.')
        base_preflight.append({**entry, 'critical_settings': common})
    return base_preflight


def recipient_instructions(checks, preflight, uploaded):
    paths = {item['sha256']: path.name for path, item in uploaded if path.suffix.lower() == '.3mf'}
    expected = {entry['attachment_sha256']: entry['critical_settings'] for entry in preflight}
    lines = ['Before starting the affected plates, reopen and freshly slice their attachments in the print-side Bambu Studio profile.']
    for check in checks:
        digest = check['attachment_sha256']
        filename = paths[digest]
        if sum(path.name.casefold() == filename.casefold() for path, _ in uploaded) != 1:
            raise ValueError('Use a unique attachment filename for the recipient check on ' + filename + '.')
        readback = []
        for setting in expected[digest]:
            if setting['key'] in PILOT_SETTING_LABELS:
                label, unit = PILOT_SETTING_LABELS[setting['key']]
                readback.append(f"{label} {setting['value']}{unit}")
        detail = 'Confirm ' + ', '.join(readback) + '. ' if readback else ''
        lines.append(f"- For {filename}, {detail}{' '.join(check['observations'].split())}")
    lines.append('Hold any plate whose settings or preview differ, and reply with the observed difference.')
    return '\n'.join(lines)


def legacy_manifest(result, name, headers, address):
    """Read the exact committed request/message on a pre-manifest Workshop service."""
    identity = result['request_id']
    if name == 'send_message' and 'event_id' in result:
        sequence = result['event_id']
        events = request('/api/call', {'name': 'get_updates', 'arguments': {'after': sequence - 1, 'limit': 1}},
            headers={**headers, 'Content-Type': 'application/json'}, address=address)['events']
        record = next((item for item in events if item.get('seq') == sequence and item.get('request_id') == identity), {})
        if 'files' not in record:
            raise ValueError('Workshop saved the message but its attachment receipt could not be verified. Retry the same submission ID.')
        files = record['files']
    else:
        record = request('/api/call', {'name': 'get_request', 'arguments': {'request_id': identity}},
            headers={**headers, 'Content-Type': 'application/json'}, address=address)
        files = record['messages'][0]['files']
    return [{key: item[key] for key in FILE_FIELDS} for item in files]


def request(route, data=None, *, headers=None, stream=None, address=ADDRESS):
    connection = http.client.HTTPConnection(*address, timeout=30)
    body = stream if stream is not None else json.dumps(data).encode() if data is not None else None
    try:
        connection.request('POST' if body is not None else 'GET', route, body, headers or {})
        response = connection.getresponse()
        raw = response.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError('Workshop response exceeds the reading limit')
        value = json.loads(raw)
        if response.status >= 400:
            raise ValueError(value.get('error', 'Workshop request failed'))
        return value
    finally:
        connection.close()


def invoke(project, task, project_root, name, arguments, *, address=ADDRESS, recipient_pilot=False):
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}', project) or not task:
        raise ValueError('Workshop access requires an application-bound project and task')
    validate(name, arguments, recipient_pilot=recipient_pilot)
    args = dict(arguments)
    paths = args.pop('attachment_paths', [])
    required = args.pop('required_attachment_paths', [])
    checks = args.pop('recipient_checks', [])
    preflight = args.get('print_preflight', [])
    root = Path(project_root).resolve(strict=True)
    sources = [project_file(root, source) for source in paths]
    from fab_sync.blender_packages import validate_reference
    for path in sources:
        if validate_reference(root, path, independent=True) == 'internal':
            raise ValueError('Use the standalone Blender ZIP for Workshop handoff: '+path.name)
    if recipient_pilot:
        base_preflight = prepare_recipient_checks(name, args, root, sources, required, checks)
        if preflight:
            args['print_preflight'] = base_preflight
    bootstrap = request('/api/bootstrap', address=address)
    headers = {'X-Workshop-Token': bootstrap['token'],
               'X-Workshop-Project': project, 'X-Workshop-Task': task}
    receipt_support = bootstrap.get('verified_attachment_receipts') is True
    versioned = preflight or 'replace_package_version' in args
    if versioned and not receipt_support:
        raise ValueError('This Workshop service does not support versioned print packages. No request was sent.')
    uploaded = [(path, upload_attachment(path, headers, address)) for path in sources]
    manifest = [item for _, item in uploaded]
    if preflight:
        validate_print_preflight(root, preflight, uploaded)
    if checks:
        args['message'] += '\n\n' + recipient_instructions(checks, preflight, uploaded)
        validate(name, args)
    if manifest:
        args['file_ids'] = [item['id'] for item in manifest]
    verify_receipt = receipt_support and 'submission_id' in args
    if verify_receipt:
        args['attachment_manifest'] = manifest
    result = request('/api/call', {'name': name, 'arguments': args},
                     headers={**headers, 'Content-Type': 'application/json'}, address=address)
    if verify_receipt or manifest:
        if not receipt_support:
            result['attachments'] = legacy_manifest(result, name, headers, address)
        if result.get('attachments') != manifest:
            raise ValueError('The Workshop receipt differs from the intended attachment set. Check the existing request and reuse the same submission ID.')
    if result.get('url', '').startswith('/'):
        result['url'] = f'http://{address[0]}:{address[1]}' + result['url']
    if checks:
        result['recipient_check_status'] = 'included_in_operator_instructions'
    return result


def tools(project='fixture', task='fixture', project_root='/tmp', *, recipient_pilot=False):
    definitions = PILOT_SCHEMAS if recipient_pilot else SCHEMAS
    return [Tool(name, DESCRIPTIONS[name], schema,
        lambda args, name=name: invoke(project, task, project_root, name, args, recipient_pilot=recipient_pilot),
        {'readOnlyHint': name in {'list_capabilities', 'read_workshop_state', 'search_resources', 'get_request', 'get_updates'},
         'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False})
        for name, schema in definitions.items()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--task', required=True)
    parser.add_argument('--project-root', required=True)
    parser.add_argument('--recipient-pilot', action='store_true')
    args = parser.parse_args()
    serve(tools(args.project, args.task, args.project_root, recipient_pilot=args.recipient_pilot),
          server_name='Physical Workshop', version='1')


if __name__ == '__main__':
    main()
