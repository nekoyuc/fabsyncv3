"""Check knowledge integrity; this does not evaluate lesson quality or fabrication.

Before applying an external-project migration, --staged-closet points to its
reviewable replacement files. Default operation checks the actual project.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote

from render_guide import render
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from fab_sync.knowledge_sources import check_sources
from fab_sync.project_registry import load_registry, project_location, resolve_artifact_path


ROOT = Path(__file__).resolve().parent
try:
    CLOSET = project_location(ROOT.parent, 'rob-closet')
except ValueError:
    CLOSET = ROOT.parent.parent / 'rob_closet'


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged-closet', type=Path)
    parser.add_argument('--check-consolidation', action='store_true',
                        help='Also verify preservation of the original seed and its unchanged evaluation status.')
    parser.add_argument('--output', type=Path, default=ROOT / 'validation/library-integrity.json')
    args = parser.parse_args()
    errors = []
    checks = {'json_files': 0, 'source_snapshots': 0, 'markdown_links': 0, 'record_references': 0}
    original_drift = []
    unavailable_originals = []

    def actual(path):
        path = path.resolve()
        legacy_closet = ROOT.parent.parent / 'rob_closet'
        if path.is_relative_to(legacy_closet):
            path = CLOSET / path.relative_to(legacy_closet)
        if args.staged_closet and path.is_relative_to(CLOSET):
            staged = args.staged_closet / path.relative_to(CLOSET)
            if staged.is_file():
                return staged
        return path

    def exists(path, context):
        if not actual(path).is_file():
            if path.resolve().is_relative_to(ROOT.resolve()):
                errors.append(f'{context}: missing {path}')
            else:
                unavailable_originals.append({'context': context, 'path': str(path)})

    def ref(value, choices, context):
        checks['record_references'] += 1
        if value not in choices:
            errors.append(f'{context}: unknown ID {value}')

    active_json = [p for p in ROOT.rglob('*.json') if 'evidence' not in p.relative_to(ROOT).parts]
    for path in active_json:
        try:
            load(path)
            checks['json_files'] += 1
        except (ValueError, OSError) as exc:
            errors.append(f'{path}: {exc}')
    index = load(ROOT / 'index.json')
    alias = load(ROOT / index['alias_register'])
    registry = load(ROOT / index['evidence_register'])
    sources = {s['source_id']: s for s in registry['sources']}
    if len(sources) != len(registry['sources']):
        errors.append('Duplicate source IDs')
    source_report = check_sources(ROOT.parent)
    errors.extend(source_report['errors'])
    checks['source_snapshots'] = source_report['snapshots_checked']
    original_drift = [f for f in source_report['findings'] if f['status'] == 'changed']
    unavailable_originals.extend(f for f in source_report['findings'] if f['status'] == 'unavailable')
    from fab_sync.knowledge_sources import source_catalog
    projects = source_catalog(ROOT.parent)
    qualified_sources = {}
    for project in projects:
        if not (ROOT / project['source_register']).is_file():
            continue
        register = load(ROOT / project['source_register'])
        for source in register['sources']:
            qualified_sources[(project['project_id'], source['source_id'])] = source

    def collection(paths, key, identity):
        records = [r for path in paths for r in load(ROOT / path)[key]]
        mapping = {r[identity]: r for r in records}
        if len(mapping) != len(records):
            errors.append('Duplicate ' + identity)
        return mapping

    lessons = {e['lesson_id']: load(ROOT / e['record_file']) for e in index['lessons']}
    evaluations = {e['evaluation_id']: load(ROOT / e['path']) for e in index['evaluations']}
    memories = [m for entry in index['memory_files'] for m in load(ROOT / entry['path'])['memories']]
    observations = collection(index.get('observation_files', [index['observations']]), 'observations', 'observation_id')
    cases = collection(index.get('case_files', [index['cases']]), 'cases', 'case_id')
    events = [json.loads(line) for path in index.get('event_files', []) for line in (ROOT / path).read_text().splitlines() if line.strip()]
    practices = load(ROOT / index['practices'])['practices']
    record_ids = list(lessons) + list(evaluations) + [m['memory_id'] for m in memories] + list(observations) + list(cases) + [p['practice_id'] for p in practices] + [e['event_id'] for e in events]
    if len(record_ids) != len(set(record_ids)):
        errors.append('Duplicate canonical record IDs')
    for kind, directory, entries in [('lessons', 'lessons', index['lessons']), ('evaluations', 'evaluations', index['evaluations'])]:
        indexed = {ROOT / e.get('record_file', e.get('path', '')) for e in entries}
        files = set((ROOT / directory).glob('*.json'))
        if kind == 'evaluations':
            files.discard(ROOT / index['transfer_backlog'])
        if files != indexed:
            errors.append(f'{kind}: unindexed or missing canonical files: {files ^ indexed}')
    for kind, entries, path_key, id_key in [('lessons', index['lessons'], 'record_file', 'lesson_id'), ('evaluations', index['evaluations'], 'path', 'evaluation_id')]:
        if len({e[id_key] for e in entries}) != len(entries):
            errors.append('Duplicate indexed ' + kind)
    for entry in index['lessons']:
        lesson = lessons[entry['lesson_id']]
        if lesson['lesson_id'] != entry['lesson_id'] or lesson['version'] != entry['version']:
            errors.append('Lesson/index identity or version mismatch: ' + entry['lesson_id'])
        for cid in lesson.get('supporting_case_ids', []):
            ref(cid, cases, entry['lesson_id'])
        for oid in lesson.get('supporting_observation_ids', []):
            ref(oid, observations, entry['lesson_id'])
        for path in lesson['evaluation_references']:
            exists(ROOT / path, entry['lesson_id'])
            evaluation = load(ROOT / path)
            if evaluation['lesson_id'] != entry['lesson_id']:
                errors.append('Evaluation assigned to wrong lesson: ' + path)
        if args.check_consolidation and lesson.get('physical_sample_count') != 0:
            errors.append('Consolidation unexpectedly changed physical sample count: ' + entry['lesson_id'])
    for entry in index['evaluations']:
        evaluation = evaluations[entry['evaluation_id']]
        ref(evaluation['lesson_id'], lessons, entry['evaluation_id'])
        if evaluation['evaluation_id'] != entry['evaluation_id']:
            errors.append('Evaluation/index identity mismatch')
        if args.check_consolidation and evaluation['status'] not in ['not_run', 'specified_not_run']:
            errors.append('Unexpected claim of evaluation execution')
    for old, new in alias['lessons'].items():
        ref(new, lessons, old)
        if old in lessons:
            errors.append('Alias also has active lesson: ' + old)
    for old, new in alias['memories'].items():
        ref(new, {m['memory_id'] for m in memories}, old)
    for mapping in alias['sources'].values():
        for old, new in mapping.items():
            ref(new, sources, old)
    identities = set()
    for mapping in alias['evaluations']:
        identity = (mapping['library'], mapping['id'])
        if identity in identities:
            errors.append('Ambiguous qualified evaluation alias')
        identities.add(identity)
        ref(mapping['canonical_id'], evaluations, str(identity))

    def source_ref(item, context):
        if isinstance(item, str):
            ref(item, sources, context)
            return
        if 'project_id' not in item:
            ref(item['source_id'], sources, context)
            if item.get('sha256') and item['sha256'] != sources.get(item['source_id'], {}).get('sha256'):
                errors.append(context + ': legacy reference hash mismatch')
            return
        key = (item['project_id'], item['source_id'])
        checks['record_references'] += 1
        source = qualified_sources.get(key)
        if not source:
            errors.append(context + ': unknown qualified source ' + str(key))
        elif item.get('sha256') not in {v['sha256'] for v in source['versions']}:
            errors.append(context + ': source reference does not pin a registered version ' + str(key))

    def walk(obj, context, key=''):
        if isinstance(obj, dict):
            if 'source_id' in obj:
                source_ref(obj, context)
            for k, value in obj.items():
                if k in ['revision_history', 'legacy_identity', 'previous_registration', 'historical_origin', 'source_id']:
                    continue
                if k in ['source_references', 'source_ids', 'original_case_source_ids']:
                    for item in value:
                        source_ref(item, context)
                elif k == 'related_case_ids':
                    for item in value:
                        ref(item, cases, context)
                elif k == 'related_observation_ids':
                    for item in value:
                        ref(item, observations, context)
                elif k == 'related_lesson_ids':
                    for item in value:
                        ref(item, lessons, context)
                elif k == 'related_event_ids':
                    for item in value:
                        ref(item, {e['event_id'] for e in events}, context)
                else:
                    walk(value, context, k)
        elif isinstance(obj, list):
            for item in obj:
                walk(item, context, key)
        elif isinstance(obj, str) and re.fullmatch(r'RC-S\d+', obj):
            ref(obj, sources, context)

    for obj in list(lessons.values()) + list(evaluations.values()) + memories + list(observations.values()) + list(cases.values()) + practices + events:
        walk(obj, 'active record')
    transfer = load(ROOT / index['transfer_backlog'])
    walk(transfer, 'transfer backlog')
    for question in transfer['questions']:
        project_ref = question['project_work_reference']
        try:
            path = resolve_artifact_path(project_location(ROOT.parent, project_ref['project_id']),
                                         project_ref['path_relative_to_project_root'])
        except ValueError as exc:
            unavailable_originals.append({'context': question['question_id'], 'detail': str(exc)})
            continue
        path = actual(path)
        exists(path, question['question_id'])
        if path.is_file():
            ref(project_ref['question_id'], {q['question_id'] for q in load(path)['questions']}, question['question_id'])

    # Markdown snapshots retain historical links; only active documents are checked.
    markdown = [(p, p) for p in ROOT.rglob('*.md') if 'evidence' not in p.relative_to(ROOT).parts]
    build_plan = args.staged_closet / 'BUILD_PLAN.md' if args.staged_closet else CLOSET / 'BUILD_PLAN.md'
    if build_plan.is_file():
        markdown.append((build_plan, CLOSET / 'BUILD_PLAN.md'))
    else:
        unavailable_originals.append({'context': 'closet build plan', 'path': str(build_plan)})
    for path, logical_path in markdown:
        text = path.read_text()
        for target in re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)', text):
            target = target.strip('<>').split('#', 1)[0]
            if not target or re.match(r'\w+://', target) or target.startswith('mailto:'):
                continue
            exists(logical_path.parent / unquote(target), str(logical_path))
            checks['markdown_links'] += 1
        if 'build_learning/' in text or 'projects/rob-closet/' in text:
            errors.append('Retired folder in active Markdown: ' + str(logical_path))
    if (ROOT / 'lessons/rob-closet.md').read_text() != render():
        errors.append('Lesson guide is stale; run python knowledge/render_guide.py')

    manifest = load(ROOT / index['consolidation_manifest'])
    for origin, item in manifest['records'].items():
        if not item['action'] or not item['destinations']:
            errors.append('Unaccounted migration input: ' + origin)
        for destination in item['destinations']:
            exists(ROOT.parent.parent / destination, origin)
    history_path = ROOT / manifest['history_reference']
    if digest(history_path) != manifest['history_sha256']:
        errors.append('Immutable pre-consolidation record history changed')
    if args.check_consolidation:
        history = load(history_path)['records']
        old_lessons = history['fab_sync/knowledge/lessons/rob-closet.json']['lessons']
        for old in old_lessons:
            current = lessons[alias['lessons'].get(old['lesson_id'], old['lesson_id'])]
            if old['lesson_id'] in alias['lessons']:
                candidates = [c for c in current['detailed_checks'] if c['origin_lesson_id'] == old['lesson_id']]
                if len(candidates) != 1 or candidates[0]['action'] != old['future_action']:
                    errors.append('Merged lesson lost a detailed action: ' + old['lesson_id'])
            elif current['claim'] != old['claim'] or current['future_action'] != old['future_action']:
                errors.append('Unmapped lesson claim/action changed: ' + old['lesson_id'])
        old_checks = history['fab_sync/knowledge/evaluations/rob-closet.json']['cases']
        for old in old_checks:
            current = evaluations[old['case_id'].replace('RC-EVAL-', 'RC-EVAL-CHECK-')]
            if old['input'] != current['input'] or old['expected_behavior'] != current['expected_behavior']:
                errors.append('Detailed evaluation scenario changed: ' + old['case_id'])
        for key, old in history.items():
            if key.startswith('rob_closet/build_learning/knowledge/evaluations/'):
                current = evaluations[old['evaluation_id'].replace('RC-EVAL-', 'RC-EVAL-REPLAY-')]
                for field in ['replay_prompt', 'transfer_prompt', 'expected_behaviors']:
                    if current[field] != old[field]:
                        errors.append('Replay/transfer evaluation changed: ' + key)
        expected = {'lessons': 15, 'evaluations': 25, 'memories': 9, 'observations': 9, 'cases': 10, 'practices': 6}
        counts = {'lessons': len([lid for lid in lessons if lid.startswith(('RC-', 'FS-L-RC-'))]),
                  'evaluations': len([eid for eid in evaluations if eid.startswith('RC-')]),
                  'memories': sum(len(load(ROOT / item['path'])['memories']) for item in index['memory_files'] if item['scope'] in ['rob-closet', 'fabsync']),
                  'observations': len([oid for oid in observations if oid.startswith('RC-')]),
                  'cases': len([cid for cid in cases if cid.startswith('RC-')]), 'practices': len(practices)}
        if counts != expected:
            errors.append('Unexpected record loss/duplication during consolidation: ' + str(counts))

    baseline_path = actual(CLOSET / 'build/source-register.json')
    exists(baseline_path, 'Closet build source register')
    if baseline_path.is_file():
        for source in load(baseline_path)['sources']:
            path = CLOSET / source['path_relative_to_closet_root']
            exists(path, source['source_id'])
            if path.is_file() and digest(path) != source['sha256']:
                original_drift.append({'build_source_id': source['source_id'], 'original': str(path)})
        checks['build_baseline_sources'] = len(load(baseline_path)['sources'])
    work_path = actual(CLOSET / 'build/open-questions.json')
    if work_path.is_file():
        for question in load(work_path)['questions']:
            for path in question['evidence_references']:
                exists(CLOSET / path, question['question_id'])
    if not args.staged_closet:
        for retired in manifest['retired_directories']:
            if (ROOT.parent.parent / retired).exists():
                errors.append('Retired directory still exists: ' + retired)
    report = {'checked_at': datetime.now(timezone.utc).isoformat(),
        'status': 'pass' if not errors else 'fail',
        'mode': 'staged_pre_removal' if args.staged_closet else 'final',
        'checks': checks, 'canonical_lessons': len(lessons), 'evaluation_definitions': len(evaluations),
        'memories': len(memories), 'observations': len(observations), 'cases': len(cases), 'practices': len(practices),
        'historical_version_discrepancies': [s['source_id'] for s in sources.values() if s.get('version_discrepancy')],
        'originals_changed_since_snapshot': original_drift, 'unavailable_originals': unavailable_originals,
        'registered_projects': len(projects), 'events': len(events), 'errors': errors,
        'limits': ['Structural and provenance validation only.', 'No physical work, human core session, lesson behavior evaluation or transfer measurement was performed.']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
