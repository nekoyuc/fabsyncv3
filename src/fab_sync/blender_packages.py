"""Retain Blender revisions in place and build exact internal or portable packages."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time
from zipfile import ZIP_DEFLATED, ZipFile

from .blender_scene import MAX_FILE, MAX_SECONDS, MAX_TOTAL, _blender, _owner_file, _success

NAME = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
REVISION = re.compile(r'[0-9a-f]{64}')
MAX_MEMBERS = 128
MANIFEST_TYPE = 'fabsync-blender-package'


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2).encode() + b'\n'


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _name(value, label):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError(f'{label} must use lowercase letters, numbers and hyphens (up to 64 characters).')
    return value


def _path(project, path):
    """Convert a project path into a portable, unambiguous archive member."""
    if not isinstance(path, str) or not path or any(c in path for c in ('\\', ':', '\0')):
        raise ValueError(f'Invalid package file path: {path!r}')
    candidate = project / path
    if not candidate.is_relative_to(project):
        raise ValueError(f'File is outside the project: {path}')
    relative = candidate.relative_to(project)
    if not relative.parts or any(part.startswith('.') for part in relative.parts):
        raise ValueError(f'Invalid package file path: {path}')
    return relative


def _read(project, path):
    relative = _path(project, path)
    try:
        return _owner_file(project, relative.as_posix(), relative.suffix.lower())
    except (ValueError, OSError) as exc:
        raise ValueError(f'Cannot read Blender package file {relative}: {exc}') from exc


def _check_bytes(project, pin):
    data = _read(project, pin['path'])
    if len(data) != pin['bytes'] or _hash(data) != pin['sha256']:
        raise ValueError(f'Pinned Blender file changed: {pin["path"]}. Save a successor revision or restore the exact file.')
    return data


# The worker sees only the staged files. In particular a linked library cannot
# read a host path just because a loaded scene names it.
_INSPECT = '''
from pathlib import Path
import bpy,json,re
def builtin_brushes(paths, libraries):
    runtime=Path(bpy.utils.system_resource('DATAFILES',path='assets/brushes'))
    brushes=set()
    for scene in bpy.data.scenes:
        settings=scene.tool_settings
        for prop in settings.bl_rna.properties:
            paint=getattr(settings,prop.identifier,None)
            asset=getattr(paint,'brush_asset_reference',None)
            if asset and asset.asset_library_type=='ESSENTIALS':
                identifier=asset.relative_asset_identifier.split('/Brush/',1)[0]
                brushes.add(Path(identifier).name)
    return {path for path in paths-libraries
            if re.search(r'/opt/blender/[0-9.]+/datafiles/assets/brushes/[^/]+\\.blend$',path)
            and Path(path).name in brushes and (runtime/Path(path).name).is_file()}

result={}
for relative in INPUTS:
    scene=Path('/work/tree')/relative
    status=bpy.ops.wm.open_mainfile(filepath=str(scene),load_ui=False,use_scripts=False)
    if 'FINISHED' not in status:
        raise ValueError('Cannot open Blender scene '+relative)
    paths=set(bpy.utils.blend_paths(absolute=False,packed=False,local=True))
    libraries={lib.filepath for lib in bpy.data.libraries
               if not lib.parent and not lib.packed_file and lib.filepath}
    brushes=builtin_brushes(paths,libraries)
    unsupported=[im.filepath for im in bpy.data.images if im.library is None and im.filepath
                 and not im.packed_files and im.source in {'SEQUENCE','TILED'}]
    result[relative]={'paths':sorted((paths|libraries)-brushes-{''}), 'unsupported':unsupported,
                      'runtime_brushes':sorted(Path(path).name for path in brushes)}
Path('/work/dependencies.json').write_text(json.dumps(result))
'''


def _inspect(work, scenes, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError('Blender dependency inspection reached its time limit.')
    result = work / 'dependencies.json'
    result.unlink(missing_ok=True)
    _success(_blender(work, 'INPUTS=' + repr(scenes) + '\n' + _INSPECT, timeout=remaining))
    return json.loads(result.read_text())


def _dependency(owner, scene, raw):
    if not raw.startswith('//'):
        raise ValueError(f'{scene} uses external path {raw!r}. Pack it or save a Blender-relative path in a successor scene.')
    relative = Path(os.path.normpath(str(Path(scene).parent / raw[2:])))
    if not relative.is_relative_to(owner) or relative == owner:
        raise ValueError(f'{scene} references {raw!r} outside its outcome directory.')
    return relative.as_posix()


def _stage(work, relative, data):
    path = work / 'tree' / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _collect(project, owner, source):
    """Inspect a scene and its linked libraries, retaining paths and exact bytes."""
    with tempfile.TemporaryDirectory(prefix='fabsync-blender-inspect-') as temporary:
        work = Path(temporary)
        deadline = time.monotonic() + MAX_SECONDS
        files = {}
        pending = {source}
        runtime_brushes = set()
        total = 0

        def add(relative):
            nonlocal total
            if len(files) >= MAX_MEMBERS:
                raise ValueError('A Blender revision exceeds the package file count limit.')
            data = _read(project, relative)
            total += len(data)
            if total > MAX_TOTAL:
                raise ValueError('A Blender revision exceeds the package byte limit.')
            _stage(work, relative, data)
            files[relative] = {'path': relative, 'sha256': _hash(data), 'bytes': len(data)}

        add(source)
        while pending:
            scene = min(pending)
            pending.remove(scene)
            inspected = _inspect(work, [scene], deadline)[scene]
            runtime_brushes.update(inspected.get('runtime_brushes', []))
            if inspected['unsupported']:
                raise ValueError(f'{scene} has unpacked tiled or sequence images: {", ".join(inspected["unsupported"])}. Pack them before retaining the scene.')
            for raw in inspected['paths']:
                relative = _dependency(owner, scene, raw)
                if relative in files:
                    continue
                try:
                    add(relative)
                except ValueError as exc:
                    raise ValueError(f'{scene} needs {raw!r}: {exc}') from exc
                if relative.lower().endswith('.blend'):
                    pending.add(relative)
    scene = files.pop(source)
    return scene, [files[p] for p in sorted(files)], sorted(runtime_brushes)


_SCHEMA = '''CREATE TABLE IF NOT EXISTS blender_revisions (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, model TEXT NOT NULL, version INTEGER NOT NULL,
    path TEXT NOT NULL UNIQUE, body TEXT NOT NULL, UNIQUE(owner, model, version)
)'''


def _record(db, query, args):
    row = db.execute(query, args).fetchone()
    return json.loads(row[0]) if row else None


def _head(db, owner, model):
    return _record(db, 'SELECT body FROM blender_revisions WHERE owner=? AND model=? ORDER BY version DESC LIMIT 1',
                   (owner, model))


def _revision(db, identity):
    if not isinstance(identity, str) or not REVISION.fullmatch(identity):
        raise ValueError('Use an exact retained Blender revision ID.')
    row = _record(db, 'SELECT body FROM blender_revisions WHERE id=?', (identity,))
    if row is None:
        raise ValueError(f'Retained Blender revision {identity} is unavailable.')
    return row


def _pins(row):
    return [row['scene'], *row['dependencies']]


def _verify(project, pins):
    for pin in pins:
        _check_bytes(project, pin)


class BlenderPackages:
    def __init__(self, workspace, slug, owner_root):
        self.workspace = workspace
        self.slug = slug
        self.project = workspace.location(slug)
        self.root = Path(owner_root).resolve(strict=True)
        self.owner = self.root.relative_to(self.project)
        if len(self.owner.parts) != 3 or self.owner.parts[:2] != ('artifacts', 'outcomes'):
            raise ValueError('Blender revisions belong to an outcome owner directory.')

    def _connect(self):
        db, _ = self.workspace._connect(self.slug)
        try:
            db.execute(_SCHEMA)
        except BaseException:
            db.close()
            raise
        return db

    def retain(self, model, scene_path, expected_revision):
        """Adopt the existing scene as one immutable revision without copying it."""
        from .web.file_keys import register
        from .web.workspace import safe_file

        model = _name(model, 'Model name')
        if expected_revision is not None and (not isinstance(expected_revision, str)
                                              or not REVISION.fullmatch(expected_revision)):
            raise ValueError('Use the exact current revision ID, or null for the first revision.')
        if not isinstance(scene_path, str):
            raise ValueError('Select a saved Blender scene inside this outcome directory.')
        relative = _path(self.project, scene_path if scene_path.startswith('artifacts/') else str(self.root / scene_path))
        if not relative.is_relative_to(self.owner) or relative.suffix.lower() != '.blend':
            raise ValueError('Select a saved Blender scene inside this outcome directory.')
        source = safe_file(self.project, relative.as_posix()).relative_to(self.project)
        if not source.is_relative_to(self.owner) or source.suffix.lower() != '.blend':
            raise ValueError('Select a saved Blender scene inside this outcome directory.')
        source = source.as_posix()
        owner = self.owner.as_posix()
        with closing(self._connect()) as db:
            known = _record(db, 'SELECT body FROM blender_revisions WHERE path=?', (source,))
            if known:
                return self._existing(known, model, expected_revision)
            self._expect(db, model, expected_revision)
        scene, dependencies, runtime_brushes = _collect(self.project, self.owner, source)
        file_key = register(self.workspace, self.slug, {}, [{'path': source}])[source]['file_key']
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            known = _record(db, 'SELECT body FROM blender_revisions WHERE path=?', (source,))
            if known:
                return self._existing(known, model, expected_revision)
            head = self._expect(db, model, expected_revision)
            _verify(self.project, [scene, *dependencies])
            row = {'owner': owner, 'model': model, 'version': head['version'] + 1 if head else 1,
                   'previous_revision': expected_revision, 'file_key': file_key, 'scene': scene,
                   'dependencies': dependencies, 'blender_builtin_brushes': runtime_brushes}
            row['revision_id'] = _hash(_json(row))
            row['current_url'] = f'/api/projects/{self.slug}/blender-models/{self.owner.name}/{model}'
            row['reference'] = {'kind': 'artifact', 'target': source,
                                'label': f'{file_key} · {model} v{row["version"]}'}
            db.execute('INSERT INTO blender_revisions VALUES (?,?,?,?,?,?)',
                       (row['revision_id'], owner, model, row['version'], source, _json(row).decode()))
            return row

    def _existing(self, row, model, expected):
        if row['owner'] != self.owner.as_posix() or row['model'] != model:
            raise ValueError('Reuse the retained revision ID for this scene. Save a new scene path for a separate managed model.')
        if expected not in (row['previous_revision'], row['revision_id']):
            raise ValueError('A retained scene cannot become a successor. Select a newly saved scene path.')
        _verify(self.project, _pins(row))
        return row

    def _expect(self, db, model, expected):
        head = _head(db, self.owner.as_posix(), model)
        if (head['revision_id'] if head else None) != expected:
            raise ValueError('The current Blender revision changed. Read it before retaining a successor.')
        return head

    def get(self, *, model=None, revision_id=None):
        with closing(self._connect()) as db:
            if revision_id is not None and model is None:
                row = _revision(db, revision_id)
            elif model is not None and revision_id is None:
                row = _head(db, self.owner.as_posix(), _name(model, 'Model name'))
                if not row:
                    raise ValueError(f'No retained Blender revisions for {model}.')
            else:
                raise ValueError('Choose a model name for its current revision or one exact revision ID.')
        _verify(self.project, _pins(row))
        return row

    def package(self, name, mode, revision_ids):
        name = _name(name, 'Package name')
        if mode not in ('internal', 'standalone'):
            raise ValueError('Choose internal or standalone packaging.')
        if (not isinstance(revision_ids, list) or not 1 <= len(revision_ids) <= 30
                or any(not isinstance(value, str) for value in revision_ids) or len(set(revision_ids)) != len(revision_ids)):
            raise ValueError('Select 1–30 distinct exact revision IDs.')
        with closing(self._connect()) as db:
            revisions = [_revision(db, identity) for identity in sorted(revision_ids)]
        by_path = {}
        for revision in revisions:
            for pin in _pins(revision):
                previous = by_path.setdefault(pin['path'], pin)
                if previous != pin:
                    raise ValueError(f'Revisions need different bytes at {pin["path"]}. Save one dependency at a versioned path.')
        if len(by_path) > MAX_MEMBERS or sum(item['bytes'] for item in by_path.values()) > MAX_TOTAL:
            raise ValueError('The selected Blender package exceeds the file count or byte limit.')
        # Receipts and archives are content-addressed. Same input and same name
        # result in the same durable path, including after a lost tool response.
        manifest = {'type': MANIFEST_TYPE, 'schema': 1, 'name': name, 'mode': mode, 'revisions': revisions}
        data = _json(manifest)
        identity = _hash(data)
        folder = self.root / 'blender-packages'
        folder.mkdir(exist_ok=True)
        if folder.resolve() != folder:
            raise ValueError('Blender package storage must be a regular owner directory.')
        destination = folder / f'{name}-{identity}.{"json" if mode == "internal" else "zip"}'
        if mode == 'internal':
            _verify(self.project, by_path.values())
        with tempfile.TemporaryDirectory(prefix='.package-', dir=folder) as temporary:
            work = Path(temporary)
            staged = work / destination.name
            if mode == 'internal':
                staged.write_bytes(data)
            elif not destination.exists():
                self._export(work, staged, data, by_path)
                if staged.stat().st_size > MAX_TOTAL:
                    raise ValueError('The standalone ZIP exceeds the package byte limit.')
                _verify_zip(staged, data, by_path)
            if staged.exists():
                try:
                    os.link(staged, destination)  # An atomic create, with no overwrite on a concurrent retry.
                except FileExistsError:
                    pass
        if destination.is_symlink():
            raise ValueError('A Blender package must be stored as a regular file.')
        if mode == 'internal':
            if destination.read_bytes() != data:
                raise ValueError('The existing internal Blender manifest is damaged.')
        else:
            _verify_zip(destination, data, by_path)
        relative = destination.relative_to(self.project).as_posix()
        return {'package_id': identity, 'package_path': relative, 'mode': mode, 'revisions': revisions,
                'reference': {'kind': 'artifact', 'target': relative, 'label': name}}

    def _export(self, work, destination, data, pins):
        for relative,pin in pins.items():
            _stage(work, relative, _check_bytes(self.project, pin))
        scenes = sorted(path for path in pins if path.lower().endswith('.blend'))
        inspected = _inspect(work, scenes, time.monotonic() + MAX_SECONDS)
        for scene, details in inspected.items():
            if details['unsupported']:
                raise ValueError(f'{scene} still uses unpacked tiled or sequence images.')
            owner = Path(*Path(scene).parts[:3])
            for raw in details['paths']:
                if _dependency(owner, scene, raw) not in pins:
                    raise ValueError(f'The standalone package is missing {raw!r} for {scene}.')
        with ZipFile(destination, 'w', compression=ZIP_DEFLATED, compresslevel=1) as archive:
            archive.writestr('manifest.json', data)
            for relative in sorted(pins):
                archive.write(work / 'tree' / relative, relative)


def _verify_zip(path, manifest, pins):
    from zipfile import BadZipFile
    try:
        with ZipFile(path) as archive:
            if (sorted(archive.namelist()) != sorted(['manifest.json', *pins])
                    or archive.getinfo('manifest.json').file_size != len(manifest)
                    or archive.read('manifest.json') != manifest):
                raise ValueError(f'Blender package manifest or file list changed: {path.name}')
            for name,pin in pins.items():
                if archive.getinfo(name).file_size != pin['bytes']:
                    raise ValueError(f'Standalone Blender package has the wrong size for {name}.')
                with archive.open(name) as stream:
                    digest = hashlib.sha256()
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        digest.update(chunk)
                if digest.hexdigest() != pin['sha256']:
                    raise ValueError(f'Standalone Blender package has changed bytes for {name}.')
    except (BadZipFile, OSError, KeyError) as exc:
        raise ValueError(f'Cannot verify standalone Blender package {path.name}: {exc}') from exc


def validate_reference(project, path, *, independent=False):
    """Use the same pinned scene/dependency checks when binding saved evidence."""
    if path.suffix.lower() not in ('.blend', '.json', '.zip'):
        return
    relative = path.relative_to(project).as_posix()
    if path.parent.name == 'blender-packages' and path.suffix.lower() in ('.json', '.zip'):
        identity = path.stem.rsplit('-', 1)[-1]
        if not REVISION.fullmatch(identity):
            return
        if path.suffix == '.json':
            data = _read(project, relative)
        else:
            from zipfile import BadZipFile
            try:
                with ZipFile(path) as archive:
                    if archive.getinfo('manifest.json').file_size > MAX_FILE:
                        raise ValueError(f'Blender package manifest is too large: {relative}')
                    data = archive.read('manifest.json')
            except (BadZipFile, OSError, KeyError) as exc:
                raise ValueError(f'Cannot read the standalone Blender package {relative}: {exc}') from exc
        if _hash(data) != identity:
            raise ValueError(f'Blender package manifest changed: {relative}')
        manifest = json.loads(data)
        mode = 'internal' if path.suffix == '.json' else 'standalone'
        if (manifest.get('type') != MANIFEST_TYPE or manifest.get('schema') != 1
                or manifest.get('mode') != mode):
            raise ValueError(f'Invalid Blender package manifest: {relative}')
        pins = {pin['path']: pin for row in manifest['revisions'] for pin in _pins(row)}
        if path.suffix == '.json':
            _verify(project, pins.values())
        else:
            _verify_zip(path, data, pins)
        return mode
    elif path.suffix.lower() == '.blend':
        db_path = project / 'artifacts/webui/workspace.sqlite3'
        if not db_path.is_file():
            return
        with closing(sqlite3.connect(db_path.as_uri()+'?mode=ro', uri=True, timeout=15)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='blender_revisions'").fetchone():
                return
            row = _record(db, 'SELECT body FROM blender_revisions WHERE path=?', (relative,))
        if row:
            if independent and row['dependencies']:
                raise ValueError(f'{relative} uses separate Blender resources. Publish its standalone ZIP as the portable evidence.')
            _verify(project, _pins(row))
