"""Design artifact descriptions and evidence-backed reusable methods."""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote

from .reviews import validate_references
from .collections import ORGANIZATION_FIELDS, validate_fields, history_defaults, organization_for, connect_catalog
from .workspace import ARTIFACT_EXTENSIONS, event, identifier, now, safe_file, text

DIMENSIONS = ('domain', 'problem', 'look', 'function', 'phase')
CATEGORIES = ('process', 'software', 'skill', 'script', 'standard', 'rendering', 'estimation', 'knowledge_consulting')
METHOD_FIELDS = ('title', 'category', 'purpose', 'when_to_use', 'tools', 'inputs', 'steps', 'outputs', 'limitations')
ARTIFACT_FIELDS = ('title', 'summary', 'collections', 'design_set', 'labels', 'relationships', *ORGANIZATION_FIELDS)
MAX_KNOWLEDGE_NOTE_CHARS = 20000
KNOWLEDGE_NOTE_WARNING_CHARS = 10000
# JSON can encode one Unicode code point as two escaped UTF-16 surrogates (12 bytes).
# Allow that encoding plus the publication's small revision/idempotency envelope.
MAX_METHOD_PUBLICATION_BODY = MAX_KNOWLEDGE_NOTE_CHARS * 12 + 16 * 1024


def clean_string(value, name, limit=12000, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f'Invalid {name}')
    return value.strip()


def relative_path(value):
    value = text(value, 'Artifact path', 2000)
    p = PurePosixPath(value)
    if p.is_absolute() or '\\' in value or any(part.startswith('.') for part in p.parts):
        raise ValueError('Use a project-relative artifact path')
    return str(p)


def readable(value):
    value = re.sub(r'\b\d{4}[-_]\d{2}[-_]\d{2}\b', '', value)
    value = re.sub(r'[-_]+', ' ', value).strip()
    return value[:1].upper() + value[1:] if value else 'Untitled artifact'


def catalog(workspace, slug):
    root = workspace.location(slug)
    state = workspace.snapshot(slug)
    metadata = state.get('artifact_metadata', {})
    organization = state.get('artifact_organization', {})
    cache = getattr(workspace, '_artifact_titles', {})
    from .documents import catalog_fields
    managed = catalog_fields(state)
    files, live = [], set()
    for base in (root / 'artifacts', root / 'renders'):
        if not base.is_dir():
            continue
        for directory, dirs, names in os.walk(base, followlinks=False):
            dirs[:] = [d for d in dirs if not d.startswith('.') and not (Path(directory) / d).is_symlink()]
            for name in names:
                path = Path(directory) / name
                if path.suffix.lower() not in ARTIFACT_EXTENSIONS:
                    continue
                relative = path.relative_to(root).as_posix()
                try:
                    path = safe_file(root, relative)
                    stat = path.stat()
                    key = (str(path), stat.st_mtime_ns, stat.st_size)
                    live.add(key)
                    if key not in cache:
                        heading = ''
                        if path.suffix.lower() == '.md':
                            with path.open(errors='replace') as f:
                                match = re.search(r'^#\s+(.+)$', f.read(65536), re.M)
                                heading = match[1].strip()[:300] if match else ''
                        fallback = readable(path.stem)
                        if path.stem.lower() in {'readme', 'checkpoint', 'report', 'results', 'manifest'}:
                            fallback = f'{readable(path.parent.name)} — {fallback}'
                            if heading:
                                heading = f'{readable(path.parent.name)} — {heading}'
                        cache[key] = heading or fallback
                except (OSError, ValueError):
                    continue
                info = metadata.get(relative, {})
                files.append({'path': relative, 'name': name, 'type': path.suffix.lower()[1:],
                              'size': stat.st_size, 'modified': stat.st_mtime,
                              'title': info.get('title') or cache[key], 'summary': info.get('summary', ''),
                              'collections': info.get('collections') or [],
                              'design_set': info.get('design_set', ''),
                              'labels': info.get('labels', []), 'relationships': info.get('relationships', []),
                              **managed.get(relative, {}),
                              'report_job_id': info.get('report_job_id'), 'described_by': info.get('updated_by'),
                              'metadata_revision': info.get('revision', 0),
                              'description_source': 'human' if info.get('human_fields') else 'manager' if info else 'file'})
    # Keep other projects' entries, but evict obsolete revisions for this project.
    workspace._artifact_titles = {k: v for k, v in cache.items() if k in live or not Path(k[0]).is_relative_to(root)}
    dates = workspace.artifact_dates(slug, [f['path'] for f in files])
    from .file_keys import register
    readable_keys = register(workspace, slug, state, files)
    known_paths = {f['path'] for f in files}
    for row in files:
        row.update(organization_for(row['path'], organization, metadata.get(row['path'], {}),
                                    ({'role':'working'} if workspace.v3 else {}) | history_defaults(row['path'], known_paths)))
        row.update({**dates[row['path']], **managed.get(row['path'], {})})
        row.update(readable_keys.get(row['path'], {}))
    from .records import annotate
    annotate(files, metadata, root)
    return connect_catalog(sorted(files, key=lambda f: (f['currency'] == 'superseded', -f['modified'], f['path'])))


def validate_artifact(row):
    validate_fields(row)
    relative_path(row.get('path'))
    clean_string(row.get('title'), 'artifact title', 300, True)
    clean_string(row.get('summary', ''), 'artifact summary', 4000)
    clean_string(row.get('design_set', ''), 'design set', 200)
    collections = row.get('collections', [])
    if not isinstance(collections, list) or len(collections) > 20:
        raise ValueError('Use up to 20 collections')
    for item in collections:
        clean_string(item, 'collection', 120, True)
    labels = row.get('labels', [])
    if not isinstance(labels, list) or len(labels) > 40:
        raise ValueError('Use up to 40 design labels')
    for label in labels:
        if not isinstance(label, dict) or label.get('dimension') not in DIMENSIONS:
            raise ValueError('Invalid design label')
        clean_string(label.get('value'), 'label value', 120, True)
    refs = row.get('relationships', [])
    validate_references(refs)
    for ref in refs:
        if ref.get('relation') not in {'derived_from', 'supports', 'depends_on', 'supersedes'}:
            raise ValueError('Invalid artifact relationship')
        if ref.get('relation') == 'supersedes':
            if ref['kind'] != 'artifact':
                raise ValueError('Supersession must identify an exact predecessor artifact path.')
            relative_path(ref['target'])
            clean_string(ref.get('scope'), 'superseded claim or use', 2000, True)
            clean_string(ref.get('reason'), 'supersession reason', 4000, True)
            if type(ref.get('whole_artifact')) is not bool:
                raise ValueError('Specify whether the entire artifact or only the named claim is superseded.')


def save_artifact(state, row, actor='Human designer', record_activity=True, job_id=None, project=None):
    validate_artifact(row)
    path = relative_path(row['path'])
    old = state.setdefault('artifact_metadata', {}).get(path, {})
    if actor == 'Human designer' and row.get('expected_revision', 0) != old.get('revision', 0):
        raise ValueError('This artifact description changed. Reopen it before saving.')
    fields = {key: row[key] for key in ARTIFACT_FIELDS if key in row}
    if actor != 'Human designer':
        fields = {key: value for key, value in fields.items() if key not in old.get('human_fields', [])}
    if 'relationships' in fields:
        from copy import deepcopy
        from .records import validate_graph
        fields['relationships'] = deepcopy(fields['relationships'])
        validate_graph(state.get('artifact_metadata', {}), path, fields['relationships'])
        for ref in fields['relationships']:
            if ref.get('relation') == 'supersedes':
                if project is None:
                    raise ValueError('Supersession needs the project source files to bind exact versions.')
                from .documents import file_sha256
                target_hash = file_sha256(safe_file(project, ref['target']))
                source_hash = file_sha256(safe_file(project, path))
                if ref.get('target_sha256') and ref['target_sha256'] != target_hash:
                    raise ValueError('The predecessor file changed. Review its current bytes before superseding it.')
                if ref.get('source_sha256') and ref['source_sha256'] != source_hash:
                    raise ValueError('The replacement file changed. Review it and use current file versions before saving this correction.')
                ref.update(target_sha256=target_hash, source_sha256=source_hash)
    updated = {**old, **fields, 'revision': old.get('revision', 0) + 1, 'updated_at': now(), 'updated_by': actor}
    if actor == 'Human designer':
        updated['human_fields'] = list(dict.fromkeys([*old.get('human_fields', []), *fields]))
    if job_id:
        updated['report_job_id'] = job_id
    state['artifact_metadata'][path] = updated
    state.setdefault('artifact_history', {}).setdefault(path, []).append({
        'at':now(), 'actor':actor, 'job_id':job_id, 'revision':updated['revision'], 'fields':fields})
    if record_activity:
        for document in state.get('documents', {}).values():
            if document['versions'][-1]['path'] == path:
                document.update({k:updated[k] for k in ('title','summary','subjects','objects','questions') if k in updated})
                document['revision'] += 1
                document['updated_at'] = now()
                document['history'].append({'at':now(),'actor':actor,'operation':'metadata',
                    'version':document['version'],'revision':document['revision'],'fields':fields,'job_id':job_id})
    if record_activity:
        event(state, 'designing', 'Artifact description updated', f"{updated['title']}\n{path}")
    return updated


def validate_observation(row):
    if not isinstance(row, dict):
        raise ValueError('Invalid method observation')
    text(row.get('key'), 'Stable method key', 160)
    if not method_key(row['key']):
        raise ValueError('A method key must contain letters or numbers')
    for key in METHOD_FIELDS:
        clean_string(row.get(key, ''), f'method {key}', 12000, key in {'title', 'purpose'})
    if row.get('category') not in CATEGORIES or row.get('outcome') not in {'success', 'partial', 'failure', 'unverified'}:
        raise ValueError('Invalid method category or outcome')
    for key in ('findings', 'candidate_reason'):
        clean_string(row.get(key, ''), key)
    validate_references(row.get('references', []))


def method_key(value):
    return re.sub(r'[^\w]+', '-', value.casefold()).strip('-')


def get_method(state, record_id):
    row = next((r for r in state.get('methods', []) if r['id'] == record_id), None)
    if not row:
        raise ValueError('Method record not found')
    # Merge redirects always point to an active record; follow defensively with a cycle check.
    seen = set()
    while row.get('merged_into'):
        if row['id'] in seen:
            raise ValueError('Invalid method merge history')
        seen.add(row['id'])
        row = next(r for r in state['methods'] if r['id'] == row['merged_into'])
    return row


def observe_method(state, row, channel, job_id):
    validate_observation(row)
    key = method_key(row['key'])
    if not key:
        raise ValueError('A method key must contain letters or numbers')
    methods = state.setdefault('methods', [])
    existing = next((m for m in methods if key in [m['key'], *m.get('aliases', [])] or
                     method_key(m['title']) == method_key(row['title'])), None)
    method = get_method(state, existing['id']) if existing else None
    if method and any(u['job_id'] == job_id for u in method['uses']):
        return method  # One reported use per task; retries and repeated summaries are not extra evidence.
    if not method:
        method = {'id': identifier(), 'key': key, 'status': 'observed', 'uses': [], 'revision': 0,
                  'created_at': now(), **{k: row.get(k, '') for k in METHOD_FIELDS}}
        methods.append(method)
    method['uses'].append({'id': identifier(), 'at': now(), 'channel': channel, 'job_id': job_id,
                           **{k: row.get(k, '') for k in METHOD_FIELDS},
                           'outcome': row['outcome'], 'findings': row.get('findings', ''),
                           'references': row.get('references', [])})
    if not method.get('edited_by') and method['status'] not in {'accepted', 'dismissed'}:
        method.update({k: row.get(k, '') for k in METHOD_FIELDS})
    if row.get('candidate_reason') and method['status'] not in {'accepted', 'dismissed'}:
        method.update(status='candidate', candidate_reason=row['candidate_reason'])
    method.update(revision=method['revision'] + 1, updated_at=now())
    event(state, channel, 'Design method recorded', f"{method['title']} · {row['outcome']}\n{row.get('findings', '')}", 'evidence')
    return method


def method_action(state, data):
    action = data.get('operation')
    if action == 'from_suggestion':
        suggestion = next((r for r in state['suggestions'] if r['id'] == data.get('suggestion_id')), None)
        if not suggestion:
            raise ValueError('Knowledge candidate not found')
        if suggestion.get('method_id'):
            return get_method(state, suggestion['method_id'])
        ref = suggestion.get('reference', '')
        refs = [{'kind':'artifact', 'target':ref, 'label':'Original project evidence'}] if ref.startswith(('artifacts/', 'renders/')) and '\n' not in ref else []
        row = observe_method(state, {'key':suggestion['title'], 'title':suggestion['title'], 'category':'process',
                             'purpose':suggestion['reason'], 'outcome':'unverified',
                             'findings':f"Imported knowledge candidate. {ref}",
                             'candidate_reason':suggestion['reason'], 'references':refs},
                             suggestion['channel'], 'suggestion:' + suggestion['id'])
        suggestion.update(method_id=row['id'], status='saved_for_review')
        return row
    if action == 'record':
        return observe_method(state, data, 'designing', 'human:' + identifier())
    method = get_method(state, data.get('id'))
    if action.startswith('revision_'):
        from .method_revisions import human_action
        return human_action(state, method, data)
    if method['revision'] != data.get('expected_revision'):
        raise ValueError('This method has newer evidence. Reopen it before saving.')
    if action == 'edit':
        for key in METHOD_FIELDS:
            clean_string(data.get(key, ''), key, required=key in {'title', 'purpose'})
        if data.get('category') not in CATEGORIES:
            raise ValueError('Invalid method category')
        method.update({k:data.get(k, '') for k in METHOD_FIELDS}, edited_by='Human designer')
    elif action in {'candidate', 'dismiss'}:
        method.update(status='candidate' if action == 'candidate' else 'dismissed', reviewed_at=now())
    elif action == 'merge':
        if method.get('publication'):
            from .method_revisions import candidates
            if candidates(method,pending=True):
                raise ValueError('Review or put aside pending revisions before consolidating this method')
        target = get_method(state, data.get('target_id'))
        if target['id'] == method['id']:
            raise ValueError('Choose a different method to merge into')
        if target['revision'] != data.get('target_revision'):
            raise ValueError('The destination method changed. Reopen the merge review.')
        target['uses'].extend(method['uses'])  # Preserve original observations and provenance.
        target['aliases'] = list(dict.fromkeys([*target.get('aliases', []), method['key'], *method.get('aliases', [])]))
        target.update(revision=target['revision'] + 1, updated_at=now())
        method['merged_into'] = target['id']
    else:
        raise ValueError('Unknown method action')
    method.update(revision=method['revision'] + 1, updated_at=now())
    event(state, 'designing', 'Design method reviewed', f"{method['title']} · {action}")
    return method


def method_digest(method):
    # Snapshot-only file labels must not invalidate an otherwise unchanged review.
    def saved(value):
        if isinstance(value, dict):
            display = {'file_key','canonical_title','document_id','document_version'} if value.get('kind') in {'artifact','document'} else set()
            return {k:saved(v) for k,v in value.items() if k not in display}
        if isinstance(value, list):return [saved(v) for v in value]
        return value
    return hashlib.sha256(json.dumps(saved(method), sort_keys=True).encode()).hexdigest()


def _markdown_label(value):
    return re.sub(r'([\\\[\]])', r'\\\1', value.replace('\n', ' '))


def method_reference(state, ref):
    """Keep published references scoped to their source, including shared-library views."""
    label = _markdown_label(ref['label'])
    prefix = f"/api/projects/{quote(ref.get('slug') or state['slug'], safe='')}"
    if ref['kind'] == 'artifact':
        url = f"{prefix}/file?path={quote(ref['target'], safe='')}"
    elif ref['kind'] == 'document':
        doc, version = ref['target'].split('@')
        url = f"{prefix}/file?document={doc}&version={version}"
    elif ref['kind'] == 'knowledge':
        url = f"/api/knowledge?path={quote(ref['target'], safe='')}"
    elif ref['kind'] == 'method':
        url = f"{prefix}/methods/{quote(ref['target'], safe='')}"
    else:
        return f"- {label}: {ref['kind']} {ref['target']}"
    return f'- [{label}]({url})'


def method_guidance(method):
    sections = []
    for key, label in [('purpose','Purpose'), ('when_to_use','When to use'), ('tools','Tools, software and versions'),
                       ('inputs','Inputs and settings'), ('steps','Procedure'), ('outputs','Expected outputs'), ('limitations','Limitations')]:
        sections += [f'## {label}', method.get(key) or 'Not recorded — needs clarification.']
    return sections


def method_evidence(state, method, fingerprint):
    """A separate, complete review record; never injected into reusable guidance."""
    sections = [f"# Reviewed evidence — {method['title']}",
                f"Source project: {state['name']} · Method: {method['id']} · Revision: {method['revision']}",
                f'Review fingerprint: {fingerprint}',
                'This record preserves method fields and reported observations at review. Linked source files are not copied or independently validated.',
                *method_guidance(method), '## Recorded uses']
    for use in method['uses']:
        sections += [f"### {use['at']} — {use['outcome']}",
                     f"Observation: {use['id']} · Component: {use['channel']} · Task: {use['job_id']}",
                     use.get('findings') or 'No result details recorded.']
        for key in METHOD_FIELDS:
            if use.get(key):
                sections += [f"#### {key.replace('_', ' ').capitalize()}", use[key]]
        sections += [method_reference(state, ref) for ref in use.get('references', [])]
    return '\n\n'.join(sections) + '\n'


def publication_draft(state, record_id, candidate_id=None):
    method = get_method(state, record_id)
    if method['status'] == 'dismissed':
        raise ValueError('Restore this method as a candidate before publishing')
    fingerprint = method_digest(method)
    candidate = None
    if candidate_id:
        from .method_revisions import get_candidate
        candidate = get_candidate(method, candidate_id, publishable=True)
    path = f"methods/{state['slug']}/{method['id']}.md"
    evidence_path = f"history/methods/{state['slug']}/{method['id']}/{fingerprint}.md"
    source = method_reference(state, {'kind':'method','target':method['id'],'label':method['title']})
    sections = [f"# {method['title']}", f"Source project: {state['name']} · Method: {method['id']}", *method_guidance(method)]
    # Consolidation can retain multiple observations from one task: count tasks once,
    # preserve conflicting outcomes, and never call repetitions independent trials.
    outcomes = ('success', 'partial', 'failure', 'unverified')
    tasks = {u['job_id'] for u in method['uses']}
    counts = {outcome:len({u['job_id'] for u in method['uses'] if u['outcome']==outcome}) for outcome in outcomes}
    summary = '; '.join(f"{counts[outcome]} {outcome}" for outcome in outcomes)
    sections += ['## Evidence and uncertainty',
                 f'{len(tasks)} recorded {"task" if len(tasks)==1 else "tasks"}: {summary}. A task may report more than one outcome. '
                 'These are reported outcomes, not a count of independent trials or proof of general applicability.']
    failures = [u for u in method['uses'] if u['outcome']=='failure']
    if failures:
        sections += ['### Reported failure examples',
                     'Most recent reported failures; review the complete record for all observations and limitations.']
        for use in failures[-3:]:
            sections += [f"- Task {use['job_id']}: {use.get('findings') or 'No result details recorded.'}\n"
                         f"  Limitations: {use.get('limitations') or 'Not recorded.'}"]
    # A few source links aid reuse. Full provenance remains in the review record.
    selected, seen = [], set()
    priority = sorted(reversed(method['uses']), key=lambda u: u['outcome'] not in {'failure', 'partial'})
    for use in priority:
        for ref in use.get('references', []):
            key = (ref['kind'], ref['target'])
            if key not in seen:
                seen.add(key)
                selected.append(ref)
    if selected:
        sections += ['### Selected sources', *[method_reference(state, ref) for ref in selected[:5]]]
    evidence_link = posixpath.relpath(evidence_path, posixpath.dirname(path))
    sections += ['### Review record', source,
                 f'- [Reviewed evidence — revision {method["revision"]}]({evidence_link})']
    body = '\n\n'.join(sections) + '\n'
    published = method.get('publication')
    if published:
        from .method_revisions import draft_body
        body = draft_body(candidate) if candidate else published['body']
        previous_path = published.get('evidence_path')
        if previous_path:
            previous_link = posixpath.relpath(previous_path, posixpath.dirname(path))
            old = f'- [Reviewed evidence — revision {published["reviewed_revision"]}]({previous_link})'
            body = body.replace(old, f'- [Reviewed evidence — revision {method["revision"]}]({evidence_link})')
        if evidence_link not in body:
            body = body.rstrip() + f'\n\n[Reviewed evidence — revision {method["revision"]}]({evidence_link})\n'
    evidence_body = method_evidence(state, method, fingerprint)
    if candidate:
        evidence_body += f'\n## Revision candidate {candidate["id"]}\n\nBase published version: {candidate["base_publication_id"]}\n'
        for p in candidate['proposals']:
            evidence_body += f'\n### {p["actor"]} · {p["source_slug"]} · {p["job_id"] or "Human request"}\n\n{p["reason"]}\n\n{p["change_summary"]}\n\n'
            evidence_body += f'Proposal: {p["id"]} · Trigger: {p["trigger"]} · Recorded: {p["at"]}\n\n'
            evidence_body += '\n'.join(method_reference(state, ref) for ref in p['references']) + '\n'
            if p.get('proposed_body','').strip():
                evidence_body += '\n#### Proposed wording\n\n'+p['proposed_body']+'\n'
    return {'body':body, 'max_body_chars':MAX_KNOWLEDGE_NOTE_CHARS,
            'warning_body_chars':KNOWLEDGE_NOTE_WARNING_CHARS, 'fingerprint':fingerprint,
            'evidence_path':evidence_path, 'evidence_body':evidence_body,
            'revision_candidate':candidate,
            'task_count':len(tasks), 'path':path, 'method':method}
