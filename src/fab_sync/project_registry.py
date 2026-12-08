"""Persistent project identities with machine-local external location bindings."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import UUID, uuid4


IDENTITY_FILE = '.fabsync-project.json'


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def registry_lock(root: Path):
    path = root / 'state/project-registry.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def load_registry(root: Path) -> dict:
    data = read_json(root / 'knowledge/projects.json', {'schema_version': 'fabsync-projects-1', 'projects': []})
    entries = data['projects']
    for key in ['project_id', 'slug']:
        values = [p[key] for p in entries]
        if len(values) != len(set(values)):
            raise ValueError(f'Duplicate {key} in project registry')
    return data


def locations(root: Path) -> dict:
    return read_json(root / 'state/project-locations.json', {'schema_version': 'fabsync-locations-1', 'projects': {}})


def find_project(root: Path, name: str) -> dict:
    matches = [p for p in load_registry(root)['projects'] if name in [p['slug'], p['project_id']]]
    if len(matches) != 1:
        raise ValueError(f'Project is not registered: {name}')
    return matches[0]


def validate_slug(slug: str) -> None:
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ValueError('Project names use lowercase letters, numbers, and hyphens only')


def external_directory(root: Path, path: Path) -> Path:
    path = path.expanduser().resolve()
    root = root.resolve()
    if path.is_relative_to(root) or root.is_relative_to(path):
        raise ValueError('Project directory must be outside and must not contain the FabSync root')
    return path


def project_location(root: Path, name: str) -> Path:
    project = find_project(root, name)
    entry = locations(root)['projects'].get(project['project_id'])
    if not entry:
        raise ValueError(f"No location on this machine for {project['slug']}; bind its external folder with register")
    path = external_directory(root, Path(entry['path']))
    identity = read_json(path / IDENTITY_FILE)
    if not identity:
        raise ValueError(f'Project unavailable or identity manifest missing: {path}')
    if (root/'state/v3.json').is_file() and identity.get('app_version')!=3:
        raise ValueError('This folder is not a v3 project. Older projects are not imported.')
    if identity.get('project_id') != project['project_id']:
        raise ValueError(f'Project identity mismatch at {path}')
    return path


def register_project(root: Path, directory: Path, slug: str, *, project_id: str | None = None,
                     legacy_locations: list[str] | None = None) -> dict:
    root = root.resolve()
    validate_slug(slug)
    directory = external_directory(root, directory)
    if not directory.is_dir():
        raise ValueError(f'Project folder does not exist: {directory}')
    with registry_lock(root):
        registry = load_registry(root)
        local = locations(root)
        identity = read_json(directory / IDENTITY_FILE)
        known = next((p for p in registry['projects'] if p['slug'] == slug), None)
        if identity:
            if (root/'state/v3.json').is_file() and identity.get('app_version')!=3:
                raise ValueError('Existing v2/legacy project identities cannot be registered in v3.')
            identifier = str(UUID(identity['project_id']))
            if project_id and identifier != project_id:
                raise ValueError('Existing project identity does not match requested ID')
        else:
            if known:
                raise ValueError('Registered project is missing its identity manifest; restore it rather than assigning an existing identity to an unrelated folder')
            identifier = str(UUID(project_id)) if project_id else str(uuid4())
            identity = {'schema_version': 'fabsync-project-1', 'project_id': identifier,
                        'name': slug, 'created_at': now(), **({'app_version':3} if (root/'state/v3.json').is_file() else {})}
        if known and known['project_id'] != identifier:
            raise ValueError(f'Name {slug} is already registered to a different project')
        other = next((p for p in registry['projects'] if p['project_id'] == identifier and p['slug'] != slug), None)
        if other:
            raise ValueError(f"This project ID is already registered as {other['slug']}")
        old_locations = list(identity.get('legacy_locations', []))
        for previous in legacy_locations or []:
            if previous not in old_locations:
                old_locations.append(previous)
        if old_locations:
            identity['legacy_locations'] = old_locations
        if read_json(directory / IDENTITY_FILE) != identity:
            write_json(directory / IDENTITY_FILE, identity)
        entry = known or {'project_id': identifier, 'slug': slug, 'name': identity['name'],
                          'registered_at': now(), 'identity_manifest': IDENTITY_FILE,
                          'source_register': f'sources/{slug}.json'}
        if not known:
            registry['projects'].append(entry)
            registry['updated_at'] = now()
            write_json(root / 'knowledge/projects.json', registry)
        local['projects'][identifier] = {'path': str(directory), 'bound_at': now()}
        write_json(root / 'state/project-locations.json', local)
        return entry


def default_projects_root(root: Path) -> Path:
    """Use the same configured project collection for creation and agent access."""
    return external_directory(root,Path(os.environ.get('FABSYNC_V3_PROJECTS_ROOT') or
        locations(root).get('default_projects_root') or root.parent/'fab_sync_v3_projects'))


def resolve_project(root: Path, slug: str, *, projects_root: Path | None = None,
                    project_directory: Path | None = None) -> Path:
    validate_slug(slug)
    if projects_root is not None and project_directory is not None:
        raise ValueError('Use either --projects-root or --project-dir')
    known = next((p for p in load_registry(root)['projects'] if p['slug'] == slug), None)
    if known and projects_root is None and project_directory is None:
        return project_location(root, slug)
    if project_directory is None:
        project_directory = (projects_root or default_projects_root(root)) / slug
    directory = external_directory(root, project_directory)
    if not directory.exists():
        if known:
            raise ValueError('Registered project unavailable; restore or bind its existing folder instead of creating an empty replacement')
        directory.mkdir(parents=True)
    register_project(root, directory, slug)
    return directory


def resolve_artifact_path(project_root: Path, value: str | Path) -> Path:
    """Resolve known historical paths without rewriting approved source records."""
    text = str(value)
    identity = read_json(project_root / IDENTITY_FILE, {})
    for previous in sorted(identity.get('legacy_locations', []), key=len, reverse=True):
        if text == previous or text.startswith(previous.rstrip('/') + '/'):
            text = text[len(previous):].lstrip('/')
            break
    path = Path(text).expanduser()
    if not path.is_absolute():
        path = project_root / path
    path = path.resolve()
    if not path.is_relative_to(project_root.resolve()):
        raise ValueError('Artifact reference escapes the selected project')
    return path
