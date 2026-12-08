"""Register external project evidence and preserve exact source versions.

python -m fab_sync.knowledge_sources --help
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from uuid import uuid4

from .project_registry import (find_project, load_registry, now, project_location, read_json,
                               register_project, registry_lock, resolve_artifact_path, write_json)


def file_hash(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def import_source(root: Path, project: str, relative_path: str, *, category: str,
                  description: str, source_id: str | None = None, snapshot: bool = True) -> dict:
    entry = find_project(root, project)
    project_root = project_location(root, project)
    path = resolve_artifact_path(project_root, relative_path)
    if not path.is_file():
        raise ValueError(f'Source does not exist: {path}')
    relative_path = path.relative_to(project_root).as_posix()
    with registry_lock(root):
        register_path = root / 'knowledge' / entry['source_register']
        registry = read_json(register_path, {'schema_version': 'fabsync-sources-3',
            'project_id': entry['project_id'], 'path_base': 'knowledge/', 'sources': []})
        if registry['schema_version'] != 'fabsync-sources-3':
            raise ValueError('Convert the legacy source register before using versioned import')
        source = next((s for s in registry['sources'] if
                       (s['source_id'] == source_id if source_id else s.get('origin', 'project') == 'project' and s.get('current_path') == relative_path)), None)
        if source is None:
            source = {'source_id': source_id or str(uuid4()), 'project_id': entry['project_id'],
                      'category': category, 'description': description, 'versions': []}
            registry['sources'].append(source)
        if source.get('origin', 'project') != 'project':
            raise ValueError('Use a new source ID when importing an external project file over an internal historical source')
        checksum = file_hash(path)
        version = next((v for v in source['versions'] if v['sha256'] == checksum), None)
        if version is None:
            version = {'version_id': checksum, 'sha256': checksum, 'byte_size': path.stat().st_size,
                       'captured_at': now(), 'path_at_capture': relative_path}
            source['versions'].append(version)
        if snapshot and not version.get('snapshot_path'):
            destination = root / 'knowledge/evidence/imports' / entry['slug'] / checksum / path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists() and file_hash(destination) != checksum:
                raise ValueError('Existing preserved evidence is corrupt; refusing overwrite')
            if not destination.exists():
                shutil.copy2(path, destination)
            if file_hash(destination) != checksum or file_hash(path) != checksum:
                raise ValueError('Source changed during capture; retry with a stable source')
            version['snapshot_path'] = destination.relative_to(root / 'knowledge').as_posix()
        source.update(origin='project', current_path=relative_path, latest_observed_sha256=checksum,
                      category=category, description=description, last_checked_at=now(), availability='available')
        if len(source['versions']) > 1:
            source['knowledge_review_required'] = True
        registry['updated_at'] = now()
        write_json(register_path, registry)
        return {'project_id': entry['project_id'], 'source_id': source['source_id'], 'sha256': checksum}


def source_catalog(root):
    """Historical provenance is independent of executable project registration."""
    root=Path(root)
    historical=read_json(root/'knowledge/source-catalog.json', {'sources':[]})['sources']
    active=load_registry(root)['projects']
    records={}
    for entry in [*historical,*active]:
        path=(root/'knowledge'/entry['source_register']).resolve()
        if not path.is_relative_to((root/'knowledge/sources').resolve()):
            raise ValueError('A source catalog register must be inside knowledge/sources.')
        prior=records.get(entry['project_id'])
        if prior and prior['source_register']!=entry['source_register']:
            raise ValueError('Conflicting source registers for a project identity.')
        records[entry['project_id']]=entry
    return list(records.values())


def check_sources(root: Path, *, project: str | None = None, refresh: bool = False) -> dict:
    report = {'checked_at': now(), 'scope': 'source identity, availability and byte integrity',
              'errors': [], 'findings': [], 'snapshots_checked': 0, 'sources_checked': 0}
    entries=source_catalog(root)
    if project:
        entries=[e for e in entries if project in {e['project_id'],e['slug']}]
        if not entries:raise ValueError('Source project not found in the evidence catalog.')
    for entry in entries:
        register_path = root / 'knowledge' / entry['source_register']
        registry = read_json(register_path)
        try:
            directory = project_location(root, entry['project_id'])
        except ValueError as exc:
            directory = None
            if 'identity mismatch' in str(exc):
                report['errors'].append(str(exc))
            report['findings'].append({'project_id': entry['project_id'], 'status': 'unavailable', 'detail': str(exc)})
        if registry is None:
            report['findings'].append({'project_id': entry['project_id'], 'status': 'no_sources_registered'})
            continue
        if registry.get('schema_version') != 'fabsync-sources-3':
            report['findings'].append({'project_id': entry['project_id'], 'status': 'legacy_register',
                                       'validator': 'knowledge/validate.py'})
            continue
        if registry['project_id'] != entry['project_id']:
            report['errors'].append(f"Source register identity mismatch: {entry['slug']}")
        seen = set()
        for source in registry['sources']:
            sid = source['source_id']
            if sid in seen:
                report['errors'].append('Duplicate source ID: ' + sid)
            seen.add(sid)
            report['sources_checked'] += 1
            if source.get('project_id') != entry['project_id']:
                report['errors'].append('Source identity mismatch: ' + sid)
            version_hashes = [v['sha256'] for v in source['versions']]
            if len(version_hashes) != len(set(version_hashes)) or source['latest_observed_sha256'] not in version_hashes:
                report['errors'].append('Invalid source version index: ' + sid)
            for version in source['versions']:
                if version['version_id'] != version['sha256']:
                    report['errors'].append('Version ID/hash mismatch: ' + sid)
                if version.get('snapshot_path'):
                    snapshot_path = (root / 'knowledge' / version['snapshot_path']).resolve()
                    if not snapshot_path.is_relative_to((root / 'knowledge/evidence').resolve()):
                        report['errors'].append('Snapshot reference escapes evidence storage: ' + sid)
                    elif not snapshot_path.is_file() or (file_hash(snapshot_path) != version['sha256'] or snapshot_path.stat().st_size != version['byte_size']):
                        report['errors'].append('Missing or changed preserved evidence: ' + sid)
                    report['snapshots_checked'] += 1
            origin = source.get('origin', 'project')
            if origin in ['fabsync', 'knowledge']:
                base = root if origin == 'fabsync' else root / 'knowledge'
                path = (base / source['current_path']).resolve()
                if not path.is_relative_to(base.resolve()):
                    raise ValueError('Historical source escapes its declared root: ' + sid)
            elif origin == 'snapshot_only':
                path = None
            elif origin == 'project':
                path = resolve_artifact_path(directory, source['current_path']) if directory else None
            else:
                raise ValueError('Unknown source origin: ' + origin)
            finding = {'project_id': entry['project_id'], 'source_id': sid}
            if source.get('knowledge_review_required'):
                finding['knowledge_review_required'] = True
            if origin == 'snapshot_only':
                finding.update(status='snapshot_only', evidence_retained=any(v.get('snapshot_path') for v in source['versions']))
            elif path is None or not path.is_file():
                finding.update(status='unavailable', evidence_retained=any(v.get('snapshot_path') for v in source['versions']))
            else:
                actual = file_hash(path)
                finding.update(status='unchanged' if actual == source['latest_observed_sha256'] else 'changed',
                               observed_sha256=actual)
                if finding['status'] == 'changed':
                    finding['knowledge_review_required'] = True
                if refresh and directory and finding['status'] == 'changed' and origin == 'project':
                    import_source(root, entry['project_id'], source['current_path'], category=source['category'],
                                  description=source['description'], source_id=sid,
                                  snapshot=any(v.get('snapshot_path') for v in source['versions']))
                    finding['new_version_registered'] = True
                    finding['knowledge_review_required'] = True
            report['findings'].append(finding)
    report['status'] = 'fail' if report['errors'] else 'pass'
    report['limits'] = ['Unavailable originals are not proof of deletion or false lessons.',
                        'Hashes do not validate meaning, physical results or applicability.',
                        'Refresh preserves old source versions and does not rewrite knowledge claims.']
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fabsync-root', type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest='command', required=True)
    register = commands.add_parser('register', help='Register or rebind an external project directory')
    register.add_argument('directory', type=Path)
    register.add_argument('--name', required=True)
    capture = commands.add_parser('import-source', help='Register an exact selected source version')
    capture.add_argument('--project', required=True)
    capture.add_argument('--path', required=True)
    capture.add_argument('--category', required=True)
    capture.add_argument('--description', required=True)
    capture.add_argument('--source-id')
    capture.add_argument('--no-snapshot', action='store_true')
    for name in ['check', 'refresh']:
        command = commands.add_parser(name)
        command.add_argument('--project')
        command.add_argument('--output', type=Path)
    resolve = commands.add_parser('resolve-path', help='Resolve a current or historical artifact reference')
    resolve.add_argument('--project', required=True)
    resolve.add_argument('path')
    args = parser.parse_args(argv)
    root = args.fabsync_root.expanduser().resolve()
    try:
        if args.command == 'register':
            result = register_project(root, args.directory, args.name)
        elif args.command == 'import-source':
            result = import_source(root, args.project, args.path, category=args.category,
                description=args.description, source_id=args.source_id, snapshot=not args.no_snapshot)
        elif args.command == 'resolve-path':
            print(resolve_artifact_path(project_location(root, args.project), args.path))
            return
        else:
            result = check_sources(root, project=args.project, refresh=args.command == 'refresh')
            if args.output:
                write_json(args.output, result)
        print(json.dumps(result, indent=2))
        if result.get('status') == 'fail':
            raise SystemExit(1)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f'Knowledge registration failed: {exc}\n')


if __name__ == '__main__':
    main()
