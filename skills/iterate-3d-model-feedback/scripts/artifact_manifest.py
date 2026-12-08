#!/usr/bin/env python3
"""Record/verify file identity only; no geometry inspection or acceptance decision."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone

FORMAT = 'model-iteration-file-identity-v2'
LEGACY_FORMAT = 'model-iteration-file-identity-v1'
ROLES = ('candidate', 'source', 'reference', 'evidence', 'dependency')


def absolute(value):
    return Path(value).expanduser().resolve()


def contained(path, root):
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ValueError(f'Artifact must be inside project root: {path}')
    return resolved


def fingerprint(path):
    before = path.stat()
    if not path.is_file():
        raise ValueError(f'Not a file: {path}')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            h.update(chunk)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError(f'File changed while hashing: {path}')
    return {'bytes': after.st_size, 'sha256': h.hexdigest()}


def create(args):
    output = absolute(args.manifest)
    if output.exists():
        raise FileExistsError(f'Refusing to overwrite manifest: {output}')
    root = absolute(args.root) if args.root else output.parent
    contained(output, root)
    files, seen = [], set()
    for role in ROLES:
        values = [args.candidate] if role == 'candidate' else getattr(args, role)
        for value in values:
            path = contained(absolute(value), root)
            if path.resolve() == output.resolve():
                raise ValueError('Manifest cannot be one of its input artifacts')
            key = (role, str(path))
            if key in seen:
                continue
            seen.add(key)
            files.append({'role': role, 'path': path.relative_to(root).as_posix(), **fingerprint(path)})
    data = {'format': FORMAT, 'project_root': Path(os.path.relpath(root, output.parent)).as_posix(),
            'created_at_utc': datetime.now(timezone.utc).isoformat(),
            'scope': 'File identities only; no geometry, render-provenance or acceptance claim.',
            'files': files}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x', encoding='utf-8') as stream:
        try:
            json.dump(data, stream, indent=2)
            stream.write('\n')
        except Exception:
            output.unlink(missing_ok=True)
            raise
    return {'status': 'RECORDED', 'manifest': str(output), 'files': len(files)}, 0


def verify(args):
    path = absolute(args.manifest)
    data = json.loads(path.read_text(encoding='utf-8'))
    if data.get('format') not in (FORMAT, LEGACY_FORMAT) or not isinstance(data.get('files'), list):
        raise ValueError('Unsupported or invalid manifest')
    if sum(entry.get('role') == 'candidate' for entry in data['files']) != 1:
        raise ValueError('Manifest must contain exactly one candidate')
    legacy = data['format'] == LEGACY_FORMAT
    if legacy:
        if bool(args.root) != bool(args.legacy_root):
            raise ValueError('Legacy relocation requires both --legacy-root and --root')
        old_root = Path(args.legacy_root).expanduser().absolute() if args.legacy_root else None
        root = absolute(args.root) if args.root else None
    else:
        if args.legacy_root:
            raise ValueError('--legacy-root applies only to version-1 manifests')
        recorded_root = Path(data['project_root'])
        if recorded_root.is_absolute():
            raise ValueError('Version-2 project_root must be relative to the manifest')
        root = absolute(args.root) if args.root else (path.parent / recorded_root).resolve()
    results = []
    for entry in data['files']:
        if entry.get('role') not in ROLES:
            raise ValueError('Invalid role')
        recorded = Path(entry['path'])
        if legacy:
            if not recorded.is_absolute():
                raise ValueError('Version-1 artifact path must be absolute')
            artifact = recorded
            if old_root is not None:
                # Lexical mapping also works when the old directory no longer exists.
                relative = recorded.relative_to(old_root)
                artifact = contained(root / relative, root)
        else:
            if recorded.is_absolute() or '..' in recorded.parts:
                raise ValueError('Version-2 artifact path must be project-relative without ..')
            artifact = contained(root / recorded, root)
        result = {'role': entry['role'], 'path': str(artifact)}
        try:
            current = fingerprint(artifact)
            result['status'] = 'MATCH' if all(current[k] == entry[k] for k in ('bytes', 'sha256')) else 'CHANGED'
        except (OSError, ValueError) as error:
            result.update(status='UNAVAILABLE', error=str(error))
        results.append(result)
    valid = all(r['status'] == 'MATCH' for r in results)
    return {'status': 'MATCH' if valid else 'MISMATCH', 'manifest': str(path), 'files': results}, 0 if valid else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('create', help='Record a new manifest without overwriting')
    make.add_argument('manifest')
    make.add_argument('--root', help='Movable project root; defaults to manifest directory')
    make.add_argument('--candidate', required=True)
    for role in ROLES[1:]:
        make.add_argument('--' + role, action='append', default=[])
    check = commands.add_parser('verify', help='Report missing/changed files; return nonzero on mismatch')
    check.add_argument('manifest')
    check.add_argument('--root', help='Override project root after relocation')
    check.add_argument('--legacy-root', help='Old root to map for a version-1 manifest; requires --root')
    args = parser.parse_args()
    try:
        report, code = create(args) if args.command == 'create' else verify(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        report, code = {'status': 'ERROR', 'error': str(error)}, 1
    print(json.dumps(report, indent=2))
    return code


if __name__ == '__main__':
    sys.exit(main())
