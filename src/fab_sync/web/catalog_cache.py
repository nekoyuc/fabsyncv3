"""Project-local, shared catalog builds with bounded filesystem freshness."""
from hashlib import sha256
import os
from pathlib import Path
import threading
import time


def runtime_tree(path):
    """Recognize extracted application bundles, not user folders named tmp/cache."""
    return (path.name.startswith('appimage_extracted_') or path.name=='squashfs-root') and (path / 'AppRun').is_file()


def candidates(root, state):
    from ..blend_aliases import linked_revision, load
    from .workspace import ARTIFACT_EXTENSIONS, safe_file
    from .file_keys import _referenced_paths
    paths = set()
    aliases = load(root)
    for base in (root / 'artifacts', root / 'renders'):
        if not base.is_dir():
            continue
        for directory, dirs, names in os.walk(base, followlinks=False):
            parent = Path(directory)
            dirs[:] = [d for d in dirs if not d.startswith('.') and not (parent / d).is_symlink()
                       and not runtime_tree(parent / d)]
            paths.update((parent / n).relative_to(root).as_posix() for n in names
                         if Path(n).suffix.lower() in ARTIFACT_EXTENSIONS)
    docs = state.get('documents', {})
    docs = docs.values() if isinstance(docs, dict) else docs
    paths.update(v['path'] for d in docs for v in d.get('versions', []))
    paths.update(state.get('artifact_metadata', {}))
    paths.update(_referenced_paths(state))
    for relative in sorted(paths):
        if Path(relative).suffix.lower() not in ARTIFACT_EXTENSIONS:
            continue
        try:
            if linked_revision(root, relative, aliases):
                continue
            path = safe_file(root, relative)
            yield relative, path, path.stat()
        except (OSError, ValueError):
            continue


class CatalogCache:
    def __init__(self, workspace, scan_interval=5):
        self.workspace = workspace
        self.scan_interval = scan_interval
        self.lock = threading.Lock()
        self.entries = {}

    def _entry(self, slug):
        with self.lock:
            return self.entries.setdefault(slug, {'scan_lock': threading.Lock(), 'build_lock': threading.Lock(),
                'scan': (None, None, float('-inf')), 'scanning': False, 'built_revision': None, 'files': None})

    def revision(self, slug, seed=None, *, force=False):
        entry = self._entry(slug)
        if seed is None:
            seed = self.workspace.read_projection(slug)[0]['catalog']
        with entry['scan_lock']:
            previous_seed, revision, checked = entry['scan']
            if force or previous_seed != seed['digest'] or time.monotonic() - checked >= self.scan_interval:
                digest = sha256(seed['digest'].encode())
                for relative, _, stat in candidates(self.workspace.location(slug), seed):
                    digest.update(repr((relative, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)).encode())
                revision = digest.hexdigest()
                entry['scan'] = (seed['digest'], revision, time.monotonic())
            return revision

    def peek_revision(self, slug, seed):
        """A status poll schedules reconciliation without waiting for a file walk."""
        entry = self._entry(slug)
        with self.lock:
            previous_seed, revision, checked = entry['scan']
            due = previous_seed != seed['digest'] or time.monotonic() - checked >= self.scan_interval
            if due and not entry['scanning']:
                entry['scanning'] = True
                def reconcile():
                    try:
                        self.revision(slug, seed)
                    except (OSError, ValueError):
                        # Catalog requests expose their own errors; a failed file
                        # scan never makes lifecycle status unavailable.
                        pass
                    finally:
                        with self.lock:
                            entry['scanning'] = False
                threading.Thread(target=reconcile, name='catalog-reconcile-'+slug, daemon=True).start()
            return revision if previous_seed == seed['digest'] else None

    def get(self, slug, *, force=False):
        entry = self._entry(slug)
        # Only one builder per project; requests in other projects proceed freely.
        with entry['build_lock']:
            seed = self.workspace.read_projection(slug)[0]['catalog']
            revision = self.revision(slug, seed, force=force)
            if revision != entry['built_revision']:
                from .design import catalog
                files = catalog(self.workspace, slug, state=seed)
                entry.update(files=files, built_revision=revision)
            return {'revision': entry['built_revision'], 'files': entry['files']}
