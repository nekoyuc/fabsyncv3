"""Path compatibility for deliberately consolidated Blender revisions."""
import json
import re
from pathlib import Path


MANIFEST = 'artifacts/webui/blender-revision-aliases.json'


def load(project, section='aliases'):
    path = project / MANIFEST
    if not path.exists():
        return {}
    if path.resolve() != path:
        raise ValueError('Blender revision aliases must be stored in the project archive.')
    record = json.loads(path.read_text())
    aliases = record.get(section, {})
    if record.get('schema') != 1 or not isinstance(aliases, dict):
        raise ValueError('Invalid Blender revision alias manifest.')
    return aliases


def canonical_revision(project, row):
    canonical = Path(row['target'])
    if (canonical.is_absolute() or not canonical.parts or canonical.suffix != '.blend'
            or any(part.startswith('.') for part in canonical.parts)
            or not re.fullmatch('[0-9a-f]{64}', row['sha256'])):
        raise ValueError('Invalid Blender revision alias target.')
    target = project / canonical
    if target.resolve() != target:
        raise ValueError('The canonical Blender revision must be a regular project file.')
    return target


def linked_revision(project, relative, aliases):
    row = aliases.get(relative)
    if not row:
        return None
    source = project / relative
    if not source.is_symlink():
        return None
    if source.resolve() != canonical_revision(project, row):
        raise ValueError('Blender revision alias no longer matches its recorded target.')
    return row


def owner_alias(root, relative):
    """Allow a declared legacy path without relaxing the owner's file boundary."""
    if not (root / relative).is_symlink():
        return None
    for project in root.parents:
        if (project / '.fabsync-project.json').is_file():
            path = (root / relative).relative_to(project).as_posix()
            row = linked_revision(project, path, load(project))
            if row:
                return (project / row['target']).relative_to(root), row['sha256']
            break
    return None
