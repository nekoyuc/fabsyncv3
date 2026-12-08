"""One human learning per lesson; versioned completion and read-only replay.

Canonical guidance remains in lessons/. Learning drafts and immutable completed
snapshots live in learning/reviews/. A recoverable write journal commits the
lesson, index, learning record and derived guide together under one file lock.
"""
from contextlib import contextmanager
from copy import deepcopy
import fcntl
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from uuid import uuid4

from fab_sync.project_registry import now, read_json, write_json
from .workspace import safe_file, text

DIMENSIONS = ('provenance', 'measurement_quality', 'conditions', 'repeatability',
              'transfer', 'causal_support', 'actionability', 'demonstrated_benefit')
DISPOSITIONS = {'accepted', 'provisional', 'rejected'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class LearningLibrary:
    def __init__(self, root):
        self.root = Path(root).resolve() / 'knowledge'
        self.directory = self.root / 'learning/reviews'
        self.journal = self.root / 'learning/.pending-completion.json'

    def _path(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or Path(relative).is_absolute():
            raise ValueError('Learning path must stay inside the knowledge library')
        return path

    @contextmanager
    def _lock(self):
        # Keep the lock outside shared knowledge; drafts/history are portable JSON.
        path = self.root.parent / 'state/learning.lock'
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            pending = read_json(self.journal)
            if pending:
                self._apply(pending)
            yield

    def _apply(self, writes):
        for relative, value in writes.items():
            path = self._path(relative)
            if isinstance(value, str):
                temporary = path.with_name(path.name + '.learning-tmp')
                temporary.write_text(value, encoding='utf-8')
                temporary.replace(path)
            else:
                write_json(path, value)
        # Regenerate only an installed guide, using its authoritative renderer.
        renderer = self.root / 'render_guide.py'
        if renderer.is_file() and any(p.startswith('lessons/') and p.endswith('.json') for p in writes):
            spec = importlib.util.spec_from_file_location('fabsync_learning_guide', renderer)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            guide = self.root / 'lessons/rob-closet.md'
            temporary = guide.with_name(guide.name + '.learning-tmp')
            temporary.write_text(module.render(), encoding='utf-8')
            temporary.replace(guide)
        self.journal.unlink(missing_ok=True)

    def _commit(self, writes):
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.journal, writes)
        self._apply(writes)

    def _index(self):
        return read_json(self.root / 'index.json', {'lessons': []})

    def _lesson(self, lesson_id):
        if not isinstance(lesson_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', lesson_id):
            raise ValueError('Invalid lesson ID')
        entry = next((e for e in self._index()['lessons'] if e['lesson_id'] == lesson_id), None)
        if not entry:
            raise FileNotFoundError('Lesson not found')
        lesson = read_json(self._path(entry['record_file']))
        if not lesson or lesson.get('lesson_id') != lesson_id:
            raise ValueError('Lesson identity does not match its index')
        return entry, lesson

    def _record(self, lesson_id):
        return read_json(self.directory / f'{lesson_id}.json', {
            'schema_version': 'fabsync-learning-review-1', 'learning_id': f'learning-{lesson_id}',
            'lesson_id': lesson_id, 'revision': 0, 'draft': None, 'completions': []})

    def _registers(self):
        return [read_json(p) for p in sorted((self.root / 'sources').glob('*.json'))]

    def _evidence(self, references):
        result = []
        registers = self._registers()
        legacy = self._index().get('evidence_register', 'sources/rob-closet.json')
        legacy_project = read_json(self._path(legacy), {}).get('project_id')
        for ref in references:
            project = ref.get('project_id') or legacy_project
            matches = [(register, source) for register in registers
                       if register.get('project_id') == project
                       for source in register.get('sources', []) if source['source_id'] == ref.get('source_id')]
            item = {'reference': deepcopy(ref), 'label': ref.get('source_id', 'Unresolved evidence'),
                    'snapshot_path': '', 'sha256': ref.get('sha256', ''), 'available': False}
            if len(matches) == 1:
                register, source = matches[0]
                sha = ref.get('sha256') or source.get('sha256')
                version = next((v for v in source.get('versions', []) if v.get('sha256') == sha), None)
                if not version and source.get('sha256') == sha:
                    version = source
                item.update(label=source.get('description') or source.get('role') or source['source_id'],
                            reference={**ref, 'project_id': project, 'sha256': sha}, sha256=sha,
                            snapshot_path=(version or {}).get('snapshot_path', ''))
                if item['snapshot_path']:
                    try:
                        path = safe_file(self.root, item['snapshot_path'])
                        item['available'] = hashlib.sha256(path.read_bytes()).hexdigest() == sha
                    except (OSError, ValueError):
                        pass
            result.append(item)
        return result

    def sources(self):
        with self._lock():
            references = [dict(project_id=r['project_id'], source_id=s['source_id'], sha256=v['sha256'])
                          for r in self._registers() for s in r.get('sources', [])
                          for v in s.get('versions', [s]) if v.get('sha256')]
            return self._evidence(references)

    def _view(self, record, lesson):
        return {**deepcopy(record), 'state': 'in_progress' if record['draft'] else
                'completed' if record['completions'] else 'not_started', 'lesson': lesson,
                'canonical_changed': bool(record['draft'] and record['draft']['base_lesson_hash'] != digest(lesson)),
                'latest': deepcopy(record['completions'][-1]) if record['completions'] else None}

    def list(self):
        with self._lock():
            rows = []
            for entry in self._index()['lessons']:
                _, lesson = self._lesson(entry['lesson_id'])
                record = self._record(lesson['lesson_id'])
                rows.append({'lesson_id': lesson['lesson_id'], 'title': lesson['title'],
                             'source_project': lesson.get('source_project_slug', ''),
                             'state': 'in_progress' if record['draft'] else
                             'completed' if record['completions'] else 'not_started',
                             'disposition': (record['completions'][-1]['disposition'] if record['completions'] else ''),
                             'completion_count': len(record['completions'])})
            return rows

    def get(self, lesson_id):
        with self._lock():
            _, lesson = self._lesson(lesson_id)
            return self._view(self._record(lesson_id), lesson)

    def _seed(self, lesson, record, reason):
        previous = record['completions'][-1] if record['completions'] else {}
        assessments = deepcopy(lesson.get('quality_assessments', []))
        for dimension in DIMENSIONS:
            if not any(a.get('dimension') == dimension for a in assessments):
                assessments.append({'dimension': dimension, 'assessment': 'unknown', 'reason': 'Not assessed.'})
        evidence = self._evidence(lesson.get('source_references', []))
        background = []
        for family, field in [('observations', 'supporting_observation_ids'), ('cases', 'supporting_case_ids')]:
            wanted = set(lesson.get(field, []))
            for path in (self.root / family).glob('*.json'):
                for item in read_json(path).get(family, []):
                    if item.get('observation_id' if family == 'observations' else 'case_id') in wanted:
                        background.append({'path': str(path.relative_to(self.root)), 'sha256': digest(item),
                                           'record': deepcopy(item)})
        findings = [b['record']['finding'] for b in background if b['record'].get('finding')]
        return {'question': previous.get('question') or lesson['title'],
                'account': previous.get('account') or ('Documentary extraction for human review:\n\n' + '\n\n'.join(findings) if findings else ''),
                'background': background, 'reasoning': previous.get('reasoning', ''),
                'conclusion': previous.get('conclusion', ''), 'disagreements': previous.get('disagreements', ''),
                'reviewer': '', 'reason': reason, 'disposition': previous.get('disposition', 'provisional'),
                'lesson': {k: deepcopy(lesson.get(k, [] if k in {'applies_when', 'does_not_establish', 'known_exceptions'} else ''))
                           for k in ('title', 'claim', 'future_action', 'applies_when', 'does_not_establish',
                                     'known_exceptions', 'quality_statement')},
                'quality_assessments': assessments, 'evidence': evidence,
                'base_lesson_hash': digest(lesson), 'base_lesson_version': lesson['version'], 'started_at': now()}

    def create(self, data):
        with self._lock():
            lesson_id = 'L-' + uuid4().hex[:12].upper()
            title = text(data.get('title'), 'Lesson title', 500)
            lesson = {'schema_version': 'fabsync-learning-3', 'lesson_id': lesson_id, 'version': 1,
                      'title': title, 'status': 'candidate', 'claim': '', 'future_action': '',
                      'applies_when': [], 'source_references': [], 'quality_statement': '',
                      'quality_assessments': [], 'evaluation_references': [],
                      'core_learning_session_references': [], 'revision_history': []}
            record = self._record(lesson_id)
            record.update(revision=1, draft=self._seed(lesson, record, 'Initial learning'))
            index = self._index()
            index['lessons'].append({'lesson_id': lesson_id, 'version': 1, 'title': title, 'status': 'candidate',
                                     'record_file': f'lessons/{lesson_id}.json', 'tags': [], 'applies_when': []})
            self._commit({f'lessons/{lesson_id}.json': lesson, 'index.json': index,
                          f'learning/reviews/{lesson_id}.json': record})
            return self._view(record, lesson)

    def act(self, lesson_id, data):
        with self._lock():
            entry, lesson = self._lesson(lesson_id)
            record = self._record(lesson_id)
            if type(data.get('expected_revision')) is not int or data['expected_revision'] != record['revision']:
                raise ValueError('This learning changed. Reopen it before saving; your draft is preserved in this browser.')
            action = data.get('action')
            if action == 'restart':
                if not record['draft']:
                    raise ValueError('No draft to reconcile')
                record.setdefault('superseded_drafts', []).append(deepcopy(record['draft']))
                record['draft'] = self._seed(lesson, record, text(data.get('reason'), 'Reason for restarting'))
            elif action in {'start', 'revisit'}:
                if record['draft']:
                    raise ValueError('A learning is already in progress')
                if (action == 'revisit') != bool(record['completions']):
                    raise ValueError('Use revisit for a completed learning, or start for an unreviewed lesson')
                reason = text(data.get('reason', 'Initial learning'), 'Reason for revisit')
                record['draft'] = self._seed(lesson, record, reason)
            elif action in {'save', 'complete'}:
                if not record['draft']:
                    raise ValueError('Start or revisit this learning before editing')
                if digest(lesson) != record['draft']['base_lesson_hash']:
                    raise ValueError('The canonical lesson changed outside this review. Reopen and reconcile it before completing.')
                supplied = data.get('draft')
                self._validate(supplied, complete=action == 'complete')
                draft = record['draft']
                for key in ('question', 'account', 'reasoning', 'conclusion', 'disagreements', 'reviewer',
                            'disposition', 'lesson', 'quality_assessments'):
                    draft[key] = deepcopy(supplied[key])
                if 'source_references' in supplied:
                    draft['evidence'] = self._evidence(supplied['source_references'])
                if action == 'complete':
                    stamp = now()
                    for assessment in draft['quality_assessments']:
                        if assessment not in lesson.get('quality_assessments', []):
                            assessment.update(reviewer=draft['reviewer'], assessed_at=stamp)
                    lesson.update(deepcopy(draft['lesson']))
                    # Existing profile entries and their original attributions survive unchanged.
                    lesson['quality_assessments'] = deepcopy(draft['quality_assessments'])
                    lesson.update(version=lesson['version'] + 1, status=draft['disposition'],
                                  source_references=[e['reference'] for e in draft['evidence']],
                                  quality_profile_review={'reviewer': draft['reviewer'], 'reviewed_at': stamp},
                                  human_review={'status': 'completed', 'reviewer': draft['reviewer'], 'reviewed_at': stamp},
                                  reviewer=draft['reviewer'], reviewed_at=stamp)
                    reference = f'learning/reviews/{lesson_id}.json'
                    lesson['core_learning_session_references'] = list(dict.fromkeys([
                        *lesson.get('core_learning_session_references', []), reference]))
                    lesson.setdefault('revision_history', []).append({'version': lesson['version'], 'recorded_at': stamp,
                        'reviewer': draft['reviewer'], 'reason': draft['reason'], 'learning_revision': len(record['completions']) + 1})
                    record['completions'].append({**deepcopy(draft), 'completed_at': stamp,
                        'learning_version': len(record['completions']) + 1, 'lesson': deepcopy(lesson)})
                    record['draft'] = None
            else:
                raise ValueError('Unknown learning action')
            record['revision'] += 1
            writes = {f'learning/reviews/{lesson_id}.json': record}
            if action == 'complete':
                index = self._index()
                indexed = next(e for e in index['lessons'] if e['lesson_id'] == lesson_id)
                indexed.update({k: deepcopy(lesson[k]) for k in ('version', 'title', 'status', 'applies_when')})
                index['updated_at'] = now()
                writes.update({entry['record_file']: lesson, 'index.json': index})
            self._commit(writes)
            return self._view(record, lesson)

    def _validate(self, draft, complete=False):
        if not isinstance(draft, dict):
            raise ValueError('Learning draft must be an object')
        for key in ('question', 'account', 'reasoning', 'conclusion', 'disagreements', 'reviewer'):
            value = draft.get(key)
            if not isinstance(value, str) or len(value) > 20000:
                raise ValueError(f'Invalid learning {key}')
            if complete and key in {'question', 'account', 'reasoning', 'conclusion', 'reviewer'}:
                text(value, key, 20000)
        if draft.get('disposition') not in DISPOSITIONS:
            raise ValueError('Choose accepted, provisional or rejected')
        lesson = draft.get('lesson')
        if not isinstance(lesson, dict) or set(lesson) != {'title', 'claim', 'future_action', 'applies_when',
                'does_not_establish', 'known_exceptions', 'quality_statement'}:
            raise ValueError('Invalid lesson fields')
        for key in ('title', 'claim', 'future_action', 'quality_statement'):
            if not isinstance(lesson[key], str) or len(lesson[key]) > 20000:
                raise ValueError(f'Invalid lesson {key}')
            if complete:
                text(lesson[key], key, 20000)
        for key in ('applies_when', 'does_not_establish', 'known_exceptions'):
            if not isinstance(lesson[key], list) or len(lesson[key]) > 100 or any(
                    not isinstance(v, str) or not v.strip() or len(v) > 4000 for v in lesson[key]):
                raise ValueError(f'Invalid {key}')
        if complete and not lesson['applies_when']:
            raise ValueError('Record the scope before completing')
        assessments = draft.get('quality_assessments')
        if not isinstance(assessments, list) or len(assessments) > 80:
            raise ValueError('Invalid quality assessments')
        for assessment in assessments:
            if not isinstance(assessment, dict) or any(not isinstance(assessment.get(k), str) or
                    not assessment[k].strip() or len(assessment[k]) > 12000 for k in ('dimension', 'assessment')):
                raise ValueError('Each quality dimension needs an assessment; unknown is allowed')
            if not isinstance(assessment.get('reason', ''), str):
                raise ValueError('Quality assessment reasons must be text')
        if not set(DIMENSIONS).issubset({a['dimension'] for a in assessments}):
            raise ValueError('Keep all eight quality dimensions; leave unassessed dimensions unknown')
        refs = draft.get('source_references', [])
        if not isinstance(refs, list) or len(refs) > 100 or any(not isinstance(r, dict) or
                not all(isinstance(r.get(k), str) and r[k].strip() for k in ('project_id', 'source_id', 'sha256'))
                for r in refs):
            raise ValueError('Evidence needs project, source and exact version references')
        if 'source_references' in draft and any(not r.get('sha256') or not re.fullmatch(r'[0-9a-f]{64}', r['sha256']) for r in refs):
            raise ValueError('Evidence references must pin an exact SHA-256')
        registered = {(register.get('project_id'), source['source_id'], version.get('sha256'))
                      for register in self._registers() for source in register.get('sources', [])
                      for version in source.get('versions', [source])}
        if any((r['project_id'], r['source_id'], r['sha256']) not in registered for r in refs):
            raise ValueError('Evidence must name a registered source version')

    def evidence(self, lesson_id, index, *, replay=False):
        with self._lock():
            _, lesson = self._lesson(lesson_id)
            record = self._record(lesson_id)
            packet = (record['completions'][-1] if record['completions'] else None) if replay else record['draft']
            items = packet['evidence'] if packet else self._evidence(lesson.get('source_references', []))
            if replay and not packet:
                raise FileNotFoundError('No completed learning to replay')
            if index < 0 or index >= len(items):
                raise FileNotFoundError('Evidence not found')
            item = items[index]
            path = safe_file(self.root, item['snapshot_path'])
            if hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
                raise ValueError('The preserved evidence changed; this version cannot be shown')
            return path
