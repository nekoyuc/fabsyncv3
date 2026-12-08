"""Read-only project performance audit; writes only this audit's evidence.json.

No model turns, project mutations, external messages, or service changes.
Run from the repository root with: python validation/booth9-performance-20261111/investigate.py
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import statistics
import tempfile
import time
import urllib.request

HERE = Path(__file__).resolve().parent
PROJECT = Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9')
DB = PROJECT / 'artifacts/webui/workspace.sqlite3'


def stamp(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')) if value else None


def seconds(job, start, end):
    return (stamp(job[end]) - stamp(job[start])).total_seconds() if job.get(start) and job.get(end) else None


def stats(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return {'n': 0}
    return {'n': len(values), 'median': round(statistics.median(values), 3),
            'p90_nearest_rank': round(values[max(0, __import__('math').ceil(len(values)*.9)-1)], 3),
            'min': round(values[0], 3), 'max': round(values[-1], 3), 'sum': round(sum(values), 3)}


def group(jobs):
    return {'jobs': len(jobs), 'status': dict(Counter(j['status'] for j in jobs)),
            'run_seconds': stats(seconds(j, 'started_at', 'finished_at') for j in jobs),
            'queue_seconds': stats(seconds(j, 'created_at', 'started_at') for j in jobs),
            'startup_to_last_turn_seconds': stats(seconds(j, 'started_at', 'turn_started_at') for j in jobs),
            'last_request_input_tokens': stats(j.get('usage', {}).get('last', {}).get('inputTokens') for j in jobs),
            'context_chars': stats(j.get('context_stats', {}).get('sent_chars') for j in jobs)}


def union_seconds(intervals):
    merged = []
    for a, b in sorted(intervals):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    return sum((b-a).total_seconds() for a, b in merged)


def rollout_audit(state):
    """Read only the five exact execution thread IDs referenced by this project.

    Do not retain reasoning text, command bodies, tool output, or unrelated sessions.
    Per-response usage is deduplicated by response_id; cumulative counters are never summed.
    """
    turn_jobs = {turn: j['id'] for j in state['jobs'] for turn in j.get('turn_ids', [])}
    thread_ids = {j['thread_id'] for j in state['jobs'] if j.get('thread_id')}
    per_job = defaultdict(lambda: {'requests': 0, 'usage': Counter(), 'input_sizes': [],
                                  'tool_intervals': [], 'compactions': 0, 'efforts': Counter()})
    threads = []; turn_timings = defaultdict(dict)
    for thread_id in sorted(thread_ids):
        paths = list(Path('/home/yucblob/.codex/sessions').glob('2026/*/*/*'+thread_id+'.jsonl'))
        for path in paths:
            types = Counter(); efforts = Counter(); seen = set(); current = None; calls = {}
            compact = []; turns = []
            with path.open() as stream:
                for line in stream:
                    row = json.loads(line); payload = row.get('payload', {}); kind = row['type']
                    types[kind] += 1
                    if kind == 'event_msg' and payload.get('type') in {'task_started', 'task_complete'}:
                        turn = payload.get('turn_id')
                        if turn in turn_jobs:
                            turn_timings[turn][payload['type']] = row['timestamp']
                    if kind == 'turn_context':
                        current = payload.get('turn_id'); turns.append(current)
                        effort = payload.get('effort'); efforts[effort] += 1
                        if current in turn_jobs:
                            per_job[turn_jobs[current]]['efforts'][effort] += 1
                    if kind == 'compacted':
                        compact.append(row['timestamp'])
                        if current in turn_jobs:
                            per_job[turn_jobs[current]]['compactions'] += 1
                    if kind == 'token_usage_record':
                        turn = payload.get('turn_id'); identity = payload.get('response_id')
                        if turn in turn_jobs and identity and identity not in seen:
                            seen.add(identity); out = per_job[turn_jobs[turn]]
                            out['requests'] += 1; out['usage'].update(payload.get('usage', {}))
                            out['input_sizes'].append(payload.get('usage', {}).get('input_tokens', 0))
                    if kind == 'response_item':
                        item_type = payload.get('type'); call_id = payload.get('call_id')
                        if item_type in {'function_call', 'custom_tool_call'}:
                            calls[call_id] = (current, stamp(row['timestamp']))
                        elif item_type in {'function_call_output', 'custom_tool_call_output'} and call_id in calls:
                            turn, start = calls.pop(call_id)
                            if turn in turn_jobs:
                                per_job[turn_jobs[turn]]['tool_intervals'].append((start, stamp(row['timestamp'])))
            threads.append({'thread_id': thread_id, 'file_bytes': path.stat().st_size,
                            'turns': len(turns), 'efforts': dict(efforts),
                            'compactions': len(compact), 'latest_compaction': compact[-1:]})
    for identity, row in per_job.items():
        row['tool_wait_union_seconds'] = round(union_seconds(row.pop('tool_intervals')), 3)
        row['request_input_stats'] = stats(row.pop('input_sizes'))
        row['usage'] = dict(row['usage']); row['efforts'] = dict(row['efforts'])
        row['turns'] = [{'turn_id':turn, **turn_timings.get(turn, {}),
                         'elapsed_seconds': (stamp(turn_timings[turn]['task_complete'])-stamp(turn_timings[turn]['task_started'])).total_seconds()
                         if {'task_started','task_complete'} <= turn_timings.get(turn, {}).keys() else None}
                        for turn, job_id in turn_jobs.items() if job_id == identity]
    return threads, dict(per_job)


def main():
    captured = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect('file:'+str(DB)+'?mode=ro', uri=True) as db:
        body = db.execute('select body from workspace where id=1').fetchone()[0]
    state = json.loads(body); jobs = state['jobs']
    out = {'captured_at': captured, 'state_version': state['version'], 'state_updated_at': state['updated_at'],
           'method': 'Read-only SQLite snapshot, exact project execution rollouts, code inspection, local serialization and disposable SQLite microbenchmark, bounded GET latency samples. No model A/B experiment.',
           'groups': {'execution': group(jobs), 'orchestrator': group([j for j in jobs if j['role']=='orchestrator']),
                      'owner': group([j for j in jobs if j['role']=='owner']), 'guide_all': group(state['guide_jobs']),
                      'guide_questions': group([j for j in state['guide_jobs'] if j.get('trigger')=='question'])},
           'triggers': dict(Counter(j.get('trigger') for j in jobs)),
           'by_trigger': {k: group([j for j in jobs if j.get('trigger')==k]) for k in sorted({j.get('trigger') for j in jobs})},
           'by_outcome': {k: group([j for j in jobs if (j.get('outcome_key') or 'orchestrator')==k])
                          for k in sorted({j.get('outcome_key') or 'orchestrator' for j in jobs})},
           'daily': {day: group([j for j in jobs if j['created_at'].startswith(day)])
                     for day in sorted({j['created_at'][:10] for j in jobs})},
           'turn_count_histogram': dict(Counter(len(j.get('turn_ids', [])) for j in jobs)),
           'failures': [{k:j.get(k) for k in ['id','created_at','finished_at','error']} for j in jobs if j['status']=='failed'],
           'recent_jobs': [{k:j.get(k) for k in ['id','role','outcome_key','status','created_at','started_at','finished_at','headline','summary','turn_ids']}
                           for j in jobs[-35:]],
           'prerequisites': [{'key':p['key'],'status':p['status']} for p in state['coordination_plan']['prerequisites']],
           'disposition': state['coordination_disposition'],
           'controls': state['project_control'],
           'outcomes': {k:{f:v.get(f) for f in ['title','status','goal_attainment','next_step']} for k,v in state['outcomes'].items()},
           'state_json_bytes': len(body.encode()), 'db_bytes': DB.stat().st_size,
           'field_json_chars': sorted([(k,len(json.dumps(v))) for k,v in state.items()], key=lambda x:-x[1])}
    intervals = [(stamp(j['started_at']), stamp(j['finished_at'])) for j in jobs if j.get('started_at') and j.get('finished_at')]
    out['calendar'] = {'span_seconds': (max(b for a,b in intervals)-min(a for a,b in intervals)).total_seconds(),
                       'executing_wall_union_seconds': union_seconds(intervals),
                       'note': 'Unoccupied wall time includes external waits, pauses and other idle periods; these records do not attribute all idle time to one cause.'}
    raw = PROJECT/'artifacts/webui/reports/raw'
    corrections = []
    for path in raw.glob('*-1.json'):
        row = json.loads(path.read_text())
        if row.get('error'):
            job = next((j for j in jobs if j['id']==row.get('job_id')), {})
            corrections.append({'job_id':row.get('job_id'), 'error':row['error'],
                                'has_second_attempt': path.with_name(path.name[:-6]+'2.json').exists(),
                                'created_at':job.get('created_at')})
    out['rejected_first_reports'] = corrections
    out['threads'], out['rollout_jobs'] = rollout_audit(state)
    benches = []
    with tempfile.TemporaryDirectory(prefix='booth9-audit-') as folder:
        test_db = sqlite3.connect(str(Path(folder)/'scratch.sqlite3'))
        test_db.execute('PRAGMA journal_mode=WAL'); test_db.execute('CREATE TABLE workspace(id INTEGER PRIMARY KEY, body TEXT)')
        test_db.execute('insert into workspace values(1, ?)', (body,)); test_db.commit()
        for _ in range(3):
            start=time.perf_counter(); copied=json.loads(body); loaded=time.perf_counter()
            before=json.dumps(copied,sort_keys=True,allow_nan=False); first=time.perf_counter()
            after=json.dumps(copied,sort_keys=True,allow_nan=False); second=time.perf_counter()
            encoded=json.dumps(copied,allow_nan=False); third=time.perf_counter()
            with test_db:
                test_db.execute('INSERT OR REPLACE INTO workspace VALUES(1,?)', (encoded,))
            end=time.perf_counter()
            benches.append({'load_seconds':loaded-start,'two_sorted_dumps_seconds':second-loaded,
                            'final_encode_seconds':third-second,'disposable_db_write_seconds':end-third,
                            'total_seconds':end-start})
        test_db.close()
    out['serialization_write_microbenchmark'] = benches
    api = []
    for _ in range(3):
        start=time.perf_counter()
        try:
            with urllib.request.urlopen('http://127.0.0.1:8767/api/projects/auto-photo-booth-9',timeout=15) as response:
                data=response.read()
            api.append({'seconds':time.perf_counter()-start,'bytes':len(data)})
        except Exception as exc:
            api.append({'seconds':time.perf_counter()-start,'error':str(exc)})
    out['api_get_samples'] = api
    (HERE/'evidence.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({k:out[k] for k in ['captured_at','state_version','groups','calendar','threads','serialization_write_microbenchmark','api_get_samples']},indent=2))


if __name__ == '__main__':
    main()
