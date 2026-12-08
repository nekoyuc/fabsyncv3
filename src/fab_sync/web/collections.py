"""Project-owned artifact organization, independent of storage directory names."""
from pathlib import PurePosixPath

FACETS = ('subjects', 'objects', 'questions')
ROLES = ('working', 'evidence', 'supporting', 'generated', 'history')
ORGANIZATION_FIELDS = (*FACETS, 'role', 'parent_report', 'bundle')


def validate_fields(row):
    from .design import clean_string, relative_path
    for key in FACETS:
        values = row.get(key, [])
        if not isinstance(values, list) or len(values) > 20:
            raise ValueError(f'Use up to 20 {key}')
        for value in values:
            clean_string(value, key, 240, True)
    if row.get('role', 'evidence') not in ROLES:
        raise ValueError('Invalid artifact role')
    for key in ('parent_report', 'bundle'):
        clean_string(row.get(key, ''), key, 2000 if key == 'parent_report' else 300)
    if row.get('parent_report'):
        relative_path(row['parent_report'])
        if row.get('path') == row['parent_report']:
            raise ValueError('An artifact cannot be its own supporting report')


def validate_organization(value):
    from .design import clean_string, relative_path
    if not isinstance(value, dict) or not isinstance(value.get('rules', []), list) or len(value.get('rules', [])) > 200:
        raise ValueError('Invalid artifact organization')
    for rule in value.get('rules', []):
        if not isinstance(rule, dict):
            raise ValueError('Invalid artifact organization rule')
        relative_path(rule.get('prefix'))
        if rule.get('child_prefix'):
            clean_string(rule['child_prefix'], 'run prefix', 240, True)
            if '/' in rule['child_prefix'] or '\\' in rule['child_prefix'] or rule['child_prefix'].startswith('.'):
                raise ValueError('Invalid run prefix')
        validate_fields(rule)
    descriptions = value.get('descriptions', {})
    if not isinstance(descriptions, dict) or set(descriptions) - set(FACETS):
        raise ValueError('Invalid collection descriptions')
    for values in descriptions.values():
        if not isinstance(values, dict) or len(values) > 200:
            raise ValueError('Invalid collection descriptions')
        for name, description in values.items():
            clean_string(name, 'collection name', 240, True)
            clean_string(description, 'collection description', 2000)


def history_defaults(path, known_paths):
    """Infer only a history role and an existing enclosing study report, never approval."""
    parts = PurePosixPath(path).parts
    boundary = next((i for i, name in enumerate(parts[:-1])
                     if name.lower() in {'development', 'history', 'revisions'}
                     or name.lower().startswith(('development-', 'history-', 'revision-'))), None)
    if boundary is None:
        return {}
    result = {'role': 'history'}
    # Retained reports keep their own files; their README then links to the enclosing study.
    # A missing/ambiguous report leaves the file independent.
    for depth in range(len(parts) - 1, 1, -1):
        parent = PurePosixPath(*parts[:depth])
        reports = [str(parent / name) for name in ('README.md', 'readme.md', 'Readme.md')
                   if str(parent / name) in known_paths and str(parent / name) != path]
        if reports:
            if len(reports) == 1:
                result['parent_report'] = reports[0]
            break
    return result


def organization_for(path, organization, metadata, defaults=None):
    # Most-specific directory rules win. Exact file descriptions override inheritance.
    result = {}
    for rule in sorted(organization.get('rules', []), key=lambda r: (len(r['prefix']), bool(r.get('child_prefix')))):
        prefix = rule['prefix'].rstrip('/')
        if path == prefix or path.startswith(prefix + '/'):
            if rule.get('child_prefix'):
                child = path[len(prefix) + 1:].split('/')[0]
                if child != rule['child_prefix'] and not child.startswith(rule['child_prefix'] + '-'):
                    continue
            result.update({k: rule[k] for k in ORGANIZATION_FIELDS if k in rule})
    result.update({k: metadata[k] for k in ORGANIZATION_FIELDS if k in metadata})
    defaults = dict(defaults or {})
    if result.get('role', defaults.get('role')) != 'history':
        defaults.pop('parent_report', None)
    return {**{k: [] for k in FACETS}, 'role':'evidence', 'parent_report':'', 'bundle':'',
            **defaults, **result}


def connect_catalog(files):
    """Keep unresolved/cyclic records discoverable and conservatively bundle drawing exports."""
    by_path = {f['path']:f for f in files}
    for row in files:
        seen = {row['path']}
        parent = row.get('parent_report', '')
        while parent:
            if parent in seen or parent not in by_path:
                row['parent_report'] = ''
                row['organization_note'] = 'Supporting report unavailable; this file is shown independently.'
                break
            seen.add(parent)
            parent = by_path[parent].get('parent_report', '')
    drawings = {}
    for row in files:
        if row['type'] in {'png', 'svg', 'pdf'} and not row.get('bundle'):
            key = str(PurePosixPath(row['path']).with_suffix(''))
            drawings.setdefault((key, row.get('parent_report', ''), row.get('role')), []).append(row)
    for (key, _, _), rows in drawings.items():
        if len(rows) > 1 and len({r['type'] for r in rows}) == len(rows):
            for row in rows:
                row['bundle'] = 'drawing:' + key
    # Explicit bundles also stay scoped to their study/directory and parent; they never cross revisions.
    for row in files:
        if row.get('bundle'):
            row['bundle_id'] = '|'.join([str(PurePosixPath(row['path']).parent), row.get('parent_report', ''), row['bundle']])
    return files


def import_catalog(workspace, slug, document, apply=False):
    """Apply an explicit, reviewable catalog without changing source files or project workflow."""
    from .design import validate_artifact, save_artifact, ARTIFACT_FIELDS
    from .workspace import safe_file, ARTIFACT_EXTENSIONS, event
    if document.get('project') != slug:
        raise ValueError('The catalog belongs to a different project')
    organization = document.get('organization', {})
    validate_organization(organization)
    rows = document.get('artifacts', [])
    if not isinstance(rows, list) or len(rows) > 1000:
        raise ValueError('Invalid artifact descriptions')
    existing = {f['path']:f for f in workspace.artifacts(slug)}
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid artifact description')
        validate_artifact(row)
        if row['path'] in seen:
            raise ValueError('Duplicate artifact description')
        seen.add(row['path'])
        path = safe_file(workspace.location(slug), row['path'])
        if path.suffix.lower() not in ARTIFACT_EXTENSIONS or row['path'] not in existing:
            raise ValueError('Artifact is outside the indexed catalog')
    def update(state):
        changed = []
        for row in rows:
            old = state.get('artifact_metadata', {}).get(row['path'], {})
            fields = {k:v for k,v in row.items() if k in ARTIFACT_FIELDS and k not in old.get('human_fields', [])}
            if any(old.get(k) != v for k,v in fields.items()):
                changed.append(row['path'])
                if apply:
                    save_artifact(state, row, 'Catalog review', record_activity=False, project=workspace.location(slug))
        changed_organization = state.get('artifact_organization') != organization
        if apply and changed_organization:
            state['artifact_organization'] = organization
        if apply and (changed or changed_organization):
            event(state, 'designing', 'Design evidence organized',
                  f'{len(changed)} artifact records updated; collections organize subjects, objects and design questions. Source files and workflow decisions are unchanged.')
        return {'descriptions_changed':len(changed), 'organization_changed':changed_organization,
                'rules':len(organization.get('rules', [])), 'paths':changed, 'applied':apply}
    return workspace.mutate(slug, update) if apply else update(workspace.snapshot(slug))
