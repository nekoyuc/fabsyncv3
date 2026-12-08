"""Small durable runtime records and rebuildable UI read projections.

The workspace row remains the workflow authority. A critical mutation folds live
records into it in the same transaction as the lifecycle change. There is no
timer, lossy buffer, or second database to coordinate at shutdown.
"""
from copy import deepcopy
import json

HOT_FIELDS = frozenset({'usage', 'usage_turn_id', 'quiet_since', 'long_running_at'})
RESOURCE_FIELDS = ('id', 'status', 'outcome_key', 'owner_label', 'started_at', 'finished_at',
                   'usage', 'turn_usage', 'subagents')


def schema(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='workspace_views_update'").fetchone():
        return
    db.execute('CREATE TABLE IF NOT EXISTS workspace_sync (id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, activity_cursor INTEGER NOT NULL)')
    db.execute('INSERT OR IGNORE INTO workspace_sync VALUES (1,0,0)')
    db.execute('CREATE TABLE IF NOT EXISTS workspace_views (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS workspace_live_jobs (channel TEXT NOT NULL, job_id TEXT NOT NULL, attempt TEXT NOT NULL, turn TEXT NOT NULL, PRIMARY KEY(channel,job_id))')
    db.execute('CREATE TABLE IF NOT EXISTS workspace_progress (channel TEXT NOT NULL, job_id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(channel,job_id))')
    db.execute('CREATE TABLE IF NOT EXISTS workspace_activity (seq INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL)')
    # Invalidate projections even for legacy/direct workspace writers. Normal
    # writers replace the projection before committing the same transaction.
    db.execute('CREATE TRIGGER IF NOT EXISTS workspace_views_insert AFTER INSERT ON workspace BEGIN DELETE FROM workspace_views; END')
    db.execute('CREATE TRIGGER IF NOT EXISTS workspace_views_update AFTER UPDATE ON workspace BEGIN DELETE FROM workspace_views; END')


def stamps(db):
    revision, cursor = db.execute('SELECT revision,activity_cursor FROM workspace_sync WHERE id=1').fetchone()
    return {'progress_revision': revision, 'activity_cursor': cursor}


def overlay(db, state):
    for channel, identity, body in db.execute('SELECT channel,job_id,body FROM workspace_progress'):
        target = next((j for j in state.get(channel, []) if j['id'] == identity), None)
        if target is not None:
            patch = json.loads(body)
            target.setdefault('turn_usage', {}).update(patch.pop('turn_usage', {}))
            target.update(patch)
    activity = [json.loads(r[0]) for r in db.execute('SELECT body FROM workspace_activity ORDER BY seq')]
    if activity:
        state['activity'] = (state.get('activity', []) + activity)[-1000:]


def save_views(db, state, *, flush=False):
    from .workspace import status_fields
    from .file_keys import _referenced_paths
    from .v3_policy import digest
    seed = {key: deepcopy(state.get(key, {})) for key in ('artifact_metadata', 'artifact_organization', 'documents')}
    seed['external_records'] = {key: {k: deepcopy(row[k]) for k in ('id', 'evidence') if k in row}
                                for key, row in state.get('external_records', {}).items()}
    seed['catalog_references'] = sorted(set(_referenced_paths(state)))
    # Use typed references, never prompts or arbitrary strings, to promote a file
    # from an otherwise hidden runtime tree into the evidence catalog.
    seed['references'] = [{'kind': 'artifact', 'target': p} for p in seed['catalog_references']]
    seed['digest'] = digest(seed)
    evidence = {key: deepcopy(state.get(key, {})) for key in ('framework', 'result_packages')}
    evidence['requirements'] = [{k: deepcopy(r[k]) for k in
        ('id', 'text', 'verification', 'status', 'content_revision', 'editorial_binding') if k in r}
        for r in state.get('requirements', [])]
    evidence['outcomes'] = {key: {k: deepcopy(row[k]) for k in
        ('scope_revision', 'goal_ids', 'work_kind') if k in row} | {
            'assessments': [{'job_id': row['assessments'][-1]['job_id']}] if row.get('assessments') else []}
        for key, row in state.get('outcomes', {}).items()}
    resources = {channel: [{k: deepcopy(j[k]) for k in RESOURCE_FIELDS if k in j}
                          for j in state.get(channel, [])] for channel in ('jobs', 'guide_jobs')}
    view = {'version': state['version'], **status_fields(state), 'resources': resources,
            'evidence': evidence, 'catalog': seed}
    db.execute('INSERT OR REPLACE INTO workspace_views VALUES (1,?)', (json.dumps(view, allow_nan=False),))
    db.execute('DELETE FROM workspace_live_jobs')
    db.executemany('INSERT INTO workspace_live_jobs VALUES (?,?,?,?)',
        [(channel, j['id'], j.get('runtime_instance', {}).get('id') or '', j.get('codex_turn_id') or '')
         for channel in ('jobs', 'guide_jobs') for j in state.get(channel, [])
         if j.get('status') in {'running', 'stopping'}])
    if flush:
        db.execute('DELETE FROM workspace_progress')
        db.execute('DELETE FROM workspace_activity')


def ensure_views(db):
    row = db.execute('SELECT body FROM workspace_views WHERE id=1').fetchone()
    if row:
        return json.loads(row[0])
    row = db.execute('SELECT body FROM workspace WHERE id=1').fetchone()
    if not row:
        return None
    state = json.loads(row[0])
    if state.get('owner_model_version') != 1:
        raise ValueError('This is not an owner-model v3 workspace.')
    overlay(db, state)
    save_views(db, state)
    return json.loads(db.execute('SELECT body FROM workspace_views WHERE id=1').fetchone()[0])


def record(workspace, slug, job, fields=None, activity=None, *, channel='jobs'):
    """Commit only observational fields, fenced to the current task/attempt/turn."""
    from .workspace import event, now
    fields = dict(fields or {})
    if channel not in {'jobs', 'guide_jobs'} or set(fields) - HOT_FIELDS:
        raise ValueError('Only observational runtime progress belongs in this store.')
    db, _ = workspace._connect(slug)
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM workspace_views WHERE id=1').fetchone():
                ensure_views(db)
            current = db.execute('SELECT attempt,turn FROM workspace_live_jobs WHERE channel=? AND job_id=?', (channel, job['id'])).fetchone()
            fence = (job.get('runtime_instance', {}).get('id') or '', job.get('codex_turn_id') or '')
            if current != fence or fields.get('usage_turn_id', fence[1]) != fence[1]:
                return False
            row = db.execute('SELECT body FROM workspace_progress WHERE channel=? AND job_id=?', (channel, job['id'])).fetchone()
            patch = json.loads(row[0]) if row else {}
            patch.update(deepcopy(fields), last_activity=now())
            if fields.get('usage') and job.get('v3'):
                patch.setdefault('turn_usage', {})[fields.get('usage_turn_id') or fence[1] or 'unidentified'] = deepcopy(fields['usage'])
            db.execute('INSERT OR REPLACE INTO workspace_progress VALUES (?,?,?)', (channel, job['id'], json.dumps(patch, allow_nan=False)))
            if activity:
                rows = {'activity': []}
                event(rows, job.get('channel', 'guide'), activity['title'], activity.get('detail', ''))
                cursor = db.execute('INSERT INTO workspace_activity(body) VALUES (?)', (json.dumps(rows['activity'][0], allow_nan=False),)).lastrowid
                db.execute('UPDATE workspace_sync SET activity_cursor=? WHERE id=1', (cursor,))
                db.execute('DELETE FROM workspace_activity WHERE seq<=?', (cursor - 1000,))
            db.execute('UPDATE workspace_sync SET revision=revision+1 WHERE id=1')
        job.update(deepcopy(fields), last_activity=patch['last_activity'])
        return True
    finally:
        db.close()
