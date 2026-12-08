"""Measure old/new readers against independent backups of the same real project."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROJECT = Path('/home/yucblob/src/fab_sync_v3_projects/auto-photo-booth-9')
SLUG = PROJECT.name


def worker(mode, copy_db):
    from fab_sync.web.workspace import Workspace, now
    counts = Counter()
    traced_write = False
    def trace(sql):
        nonlocal traced_write
        q = sql[:100].upper()
        if q.startswith('BEGIN'): traced_write = False
        if q.startswith('SELECT BODY FROM WORKSPACE '): counts['full_row_reads'] += 1
        # SQLite repeats the outer SQL in trace callbacks while firing triggers.
        if q.startswith('INSERT OR REPLACE INTO WORKSPACE ') and not traced_write:
            counts['full_row_writes'] += 1
            traced_write = True
    class Clone(Workspace):
        def _connect(self, slug):
            assert slug == SLUG
            db = sqlite3.connect(copy_db, timeout=15)
            db.execute('PRAGMA journal_mode=WAL')
            if mode == 'after':
                from fab_sync.web.live_store import schema
                with db: schema(db)
            db.set_trace_callback(trace)
            return db, PROJECT
    w = Clone(ROOT)
    result = {'cases': {}}
    def measure(name, operation, repeat=1):
        values = []
        counts.clear()
        for _ in range(repeat):
            start = time.perf_counter()
            value = operation()
            values.append(time.perf_counter()-start)
        result['cases'][name] = {'median_seconds': statistics.median(values), 'samples': len(values), **counts}
        return value
    state = measure('snapshot', lambda: w.snapshot(SLUG), 3)
    result['version'] = state['version']
    result['full_response_bytes'] = len(json.dumps(state).encode())
    if mode == 'after':
        measure('initialize_projection', lambda: w.read_projection(SLUG))
        update = measure('unchanged_update', lambda: w.updates(SLUG, version=state['version']), 20)
        result['unchanged_update_bytes'] = len(json.dumps(update).encode())
        assert update['project_status'] == state['project_status']
        assert update['channel_status'] == state['channel_status']
        with sqlite3.connect(copy_db) as db:
            result['projection_bytes'] = db.execute('SELECT length(body) FROM workspace_views').fetchone()[0]
            before_keys = dict(db.execute('SELECT path,file_key FROM file_key_paths'))
        catalog = measure('catalog_cold', lambda: w.catalog_cache.get(SLUG))
        measure('catalog_warm', lambda: w.catalog_cache.get(SLUG), 5)
        files = catalog['files']
        with sqlite3.connect(copy_db) as db:
            after_keys = dict(db.execute('SELECT path,file_key FROM file_key_paths'))
        result['existing_file_ids_preserved'] = all(after_keys.get(p) == key for p, key in before_keys.items())
        result['existing_file_id_count'] = len(before_keys)
        seed = w.read_projection(SLUG)[0]['catalog']
        from fab_sync.web.catalog_cache import candidates
        visible = {p for p, _, _ in candidates(PROJECT, seed)}
        result['promoted_candidates_present'] = visible == {f['path'] for f in files}
        assert result['existing_file_ids_preserved'] and result['promoted_candidates_present']
    else:
        files = measure('catalog_cold', lambda: w.artifacts(SLUG))
        measure('catalog_warm', lambda: w.artifacts(SLUG), 2)
    result['catalog_files'] = len(files)
    result['catalog_response_bytes'] = len(json.dumps(files).encode())
    job = {'id':'isolated-progress-probe','channel':'orchestrator','status':'running','v3':True,
           'started_at':now(),'runtime_instance':{'id':'probe-attempt'},'codex_turn_id':'probe-turn'}
    w.mutate(SLUG, lambda s: s['jobs'].append(deepcopy(job)))
    if mode == 'after':
        with sqlite3.connect(copy_db) as db:
            body_before = db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
        measure('heartbeat', lambda: w.record_progress(SLUG, job), 30)
        measure('usage_and_activity', lambda: w.record_progress(SLUG, job,
            {'usage':{'last':{'totalTokens':17}},'usage_turn_id':'probe-turn'},
            {'title':'Command completed','detail':'Isolated benchmark'}), 30)
        with sqlite3.connect(copy_db) as db:
            body_after = db.execute('SELECT body FROM workspace WHERE id=1').fetchone()[0]
        assert body_before == body_after
        result['main_row_unchanged_by_60_progress_writes'] = True
    else:
        measure('heartbeat', lambda: w.mutate(SLUG, lambda s: s['jobs'][-1].update(last_activity=now())), 10)
    measure('critical_mutation', lambda: w.mutate(SLUG, lambda s: s['jobs'][-1].update(diagnostic_phase_at=now())), 5)
    result['method'] = 'Independent SQLite backups; source artifacts read only; local samples include other test activity. No model speed claim.'
    print(json.dumps(result))


def main():
    if len(sys.argv) > 1:
        worker(sys.argv[1], sys.argv[2]); return
    with tempfile.TemporaryDirectory(prefix='fabsync-integrated-benchmark-') as folder:
        folder = Path(folder)
        source = PROJECT/'artifacts/webui/workspace.sqlite3'
        with sqlite3.connect('file:'+str(source)+'?mode=ro',uri=True) as db:
            with sqlite3.connect(folder/'original.sqlite3') as dest: db.backup(dest)
        old_src = folder/'old-src'
        shutil.copytree(ROOT/'src', old_src, ignore=shutil.ignore_patterns('__pycache__'))
        for path in (HERE/'before/src/fab_sync/web').rglob('*'):
            if path.is_file():
                dest = old_src/'fab_sync/web'/path.relative_to(HERE/'before/src/fab_sync/web')
                shutil.copy2(path, dest)
        results = {}
        for mode in ('before', 'after'):
            copy_db = folder/(mode+'.sqlite3')
            shutil.copy2(folder/'original.sqlite3', copy_db)
            env = dict(os.environ, PYTHONPATH=str(old_src if mode == 'before' else ROOT/'src'))
            output = subprocess.check_output([sys.executable, str(Path(__file__).resolve()), mode, str(copy_db)],env=env,text=True)
            results[mode] = json.loads(output)
            (HERE/'benchmark.json').write_text(json.dumps(results,indent=2)+'\n')
        print(json.dumps(results, indent=2))


if __name__ == '__main__': main()
