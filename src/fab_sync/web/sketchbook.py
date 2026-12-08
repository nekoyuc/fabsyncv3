"""Loose project scraps: no approval states, required titles or prescribed meaning.

Humans arrange and connect; agents append short, attributed contributions only.
All changes use the existing project transaction. Source files remain project-owned.
"""
from copy import deepcopy
import math
from urllib.parse import urlsplit

from .workspace import event, identifier, now
from .reviews import validate_references


def optional(value, name, limit):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f'{name} must be text up to {limit} characters')
    return value.strip()


def validate_fragment(row, agent=False):
    if not isinstance(row, dict):
        raise ValueError('Invalid sketchbook contribution')
    body = optional(row.get('text', ''), 'Note', 500 if agent else 1200)
    optional(row.get('subject', ''), 'Subject', 120)
    url = optional(row.get('url', ''), 'Reference URL', 2000)
    if url:
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in {'https', 'http'} or not parsed.netloc or parsed.username or parsed.password:
                raise ValueError()
        except ValueError:
            raise ValueError('Use a public HTTP or HTTPS reference URL') from None
    refs = row.get('references', [])
    validate_references(refs)
    if len(refs) > 5:
        raise ValueError('Attach at most five references to a scrap')
    sketch = row.get('sketch')
    if sketch is not None:
        if (not isinstance(sketch, dict) or set(sketch) != {'width', 'height', 'strokes'}
                or sketch['width'] != 800 or sketch['height'] != 520
                or not isinstance(sketch['strokes'], list) or not 1 <= len(sketch['strokes']) <= 160):
            raise ValueError('Use vector strokes on the 800 by 520 sketch surface')
        count = 0
        for stroke in sketch['strokes']:
            if not isinstance(stroke, list) or not 1 <= len(stroke) <= 2000:
                raise ValueError('Invalid vector stroke')
            count += len(stroke)
            for point in stroke:
                if (not isinstance(point, list) or len(point) != 2 or any(
                        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                        or not 0 <= v <= limit for v, limit in zip(point, (800, 520)))):
                    raise ValueError('Vector points must stay inside the sketch surface')
        if count > 6000:
            raise ValueError('Keep a sketch to at most 6000 vector points')
    if not body and not url and not refs and not sketch:
        raise ValueError('Add a note, vector sketch or reference')
    if agent:
        optional(row.get('key', ''), 'Contribution key', 120)
        if not row.get('key', '').strip():
            raise ValueError('Agent scraps need a stable key within the task')


def _book(state):
    return state.setdefault('sketchbook', {'fragments': [], 'connections': []})


def _get(book, fragment_id):
    row = next((f for f in book['fragments'] if f['id'] == fragment_id), None)
    if not row:
        raise ValueError('Sketchbook scrap not found')
    return row


def _revision(row, data):
    if type(data.get('expected_revision')) is not int or data['expected_revision'] != row['revision']:
        raise ValueError('This scrap changed. Reopen it before saving; your local draft is retained.')


def _references(row, state, project):
    from .documents import resolve
    from .workspace import safe_file, ARTIFACT_EXTENSIONS
    for ref in row.get('references', []):
        if ref['kind'] == 'document':
            resolve(state, ref['target'])
        elif ref['kind'] == 'artifact':
            if safe_file(project, ref['target']).suffix.lower() not in ARTIFACT_EXTENSIONS:
                raise ValueError('Unsupported project reference')


def add(state, row, project, *, actor='Human', job_id=None, request_id=None):
    agent = job_id is not None
    validate_fragment(row, agent=agent)
    _references(row, state, project)
    book = _book(state)
    key = row.get('key', '') if agent else request_id
    if not agent and (not isinstance(key, str) or not 1 <= len(key) <= 120):
        raise ValueError('Scrap submission needs an identifier')
    signature = {k: deepcopy(row.get(k, [] if k == 'references' else '')) for k in ('text', 'subject', 'url', 'references')}
    signature['sketch'] = deepcopy(row.get('sketch'))
    previous = next((f for f in book['fragments'] if f.get('submission_key') == key and f.get('job_id') == job_id), None)
    if previous:
        if previous.get('submission') != signature:
            raise ValueError('This submission identifier belongs to a different scrap')
        return previous
    if agent and sum(f.get('job_id') == job_id for f in book['fragments']) >= 3:
        raise ValueError('Keep agent contributions to at most three short scraps per task')
    at = now()
    # Automatic positions only affect the new scrap. Existing arrangements never move.
    index = len(book['fragments'])
    row = {**signature, 'id': identifier(), 'revision': 1, 'created_at': at, 'updated_at': at,
           'actor': actor, 'job_id': job_id, 'submission_key': key, 'submission': signature,
           'position': {'x': 40 + (index % 4) * 300, 'y': 40 + (index // 4) * 360},
           'archived': False, 'history': []}
    book['fragments'].append(row)
    event(state, 'designing', 'Sketchbook scrap added', row['text'][:160] or 'A visual or reference', 'update')
    return row


def action(state, data, project):
    operation = data.get('operation')
    if operation == 'add':
        return add(state, data, project, request_id=data.get('request_id'))
    book = _book(state)
    if operation == 'connect':
        source, target = data.get('source'), data.get('target')
        if source == target:
            raise ValueError('Choose two different scraps')
        for key in (source, target):
            if _get(book, key)['archived']:
                raise ValueError('Restore a scrap before connecting it')
        existing = next((c for c in book['connections'] if {c['source'], c['target']} == {source, target}), None)
        if existing:
            return existing
        connection = {'id': identifier(), 'source': source, 'target': target,
                      'label': optional(data.get('label', ''), 'Connection note', 160), 'actor': 'Human', 'created_at': now()}
        book['connections'].append(connection)
        return connection
    if operation == 'disconnect':
        connection = next((c for c in book['connections'] if c['id'] == data.get('id')), None)
        if not connection:
            raise ValueError('Connection not found')
        book.setdefault('connection_history', []).append({**connection, 'removed_at': now()})
        book['connections'].remove(connection)
        return connection
    row = _get(book, data.get('id'))
    _revision(row, data)
    previous = deepcopy({k: v for k, v in row.items() if k not in {'history', 'submission'}})
    if operation == 'move':
        position = data.get('position')
        if not isinstance(position, dict) or set(position) != {'x', 'y'} or any(
                isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 10000
                for v in position.values()):
            raise ValueError('Place scraps between 0 and 10000 on the board')
        row['position'] = position
    elif operation == 'edit':
        validate_fragment(data)
        _references(data, state, project)
        row.update({k: deepcopy(data.get(k, [] if k == 'references' else '')) for k in ('text', 'subject', 'url', 'references')})
        row['sketch'] = deepcopy(data.get('sketch'))
    elif operation in {'archive', 'restore'}:
        row['archived'] = operation == 'archive'
    else:
        raise ValueError('Unknown sketchbook action')
    row['history'].append({'at': now(), 'by': 'Human', 'operation': operation, 'before': previous})
    row.update(revision=row['revision'] + 1, updated_at=now(), edited_by='Human')
    return row
