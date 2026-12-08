"""Project-owned UI records; imported evidence is never rewritten."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from fab_sync.project_registry import load_registry, now, project_location, read_json, resolve_project

CHANNELS = {'orchestrator', 'guide', 'owner'}
STATUSES = {'idle', 'active', 'needs_input', 'paused', 'complete', 'blocked'}
ARTIFACT_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg', '.stl', '.pdf', '.md', '.txt', '.json', '.html', '.blend', '.3mf', '.zip', '.glb', '.obj', '.py', '.sh', '.js', '.csv', '.docx', '.xlsx', '.pptx', '.heic', '.tif', '.tiff', '.step', '.stp', '.igs', '.iges', '.bin', '.mp4', '.webm', '.mov'}


def identifier():
    return uuid4().hex[:16]


def text(value, name='Text', limit=12000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{name} must contain 1–{limit} characters')
    return value.strip()


def channel(value):
    if value not in CHANNELS:
        raise ValueError('Use an outcome owner, orchestrator or Guide route.')
    return value


def event(state, channel, title, detail='', kind='update'):
    state['activity'].append({'id': identifier(), 'at': now(), 'channel': channel,
                              'title': title, 'detail': detail, 'kind': kind})
    state['activity'] = state['activity'][-1000:]


def safe_file(base: Path, relative: str) -> Path:
    path = (base / relative).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError(f'File reference leaves the available workspace: {relative}')
    parts = Path(relative).parts
    if any(p.startswith('.') for p in parts):
        if parts[:3] == ('artifacts', 'webui', '.context'):
            from .context import source_file
            return source_file(base, relative)
        raise ValueError(f'Hidden paths are not available as file references: {relative}')
    available = path.is_file()
    if Path(relative).suffix == '.blend' and (not available or (base / relative).is_symlink()):
        from ..blend_aliases import canonical_revision, linked_revision, load
        if (base / relative).is_symlink():
            alias = linked_revision(base, relative, load(base))
        elif not available and not path.exists():
            # A frozen document's relative link can retain its original
            # revision even when the document was published on its own.
            alias = load(base, 'document_links').get(relative)
            if alias:
                path = canonical_revision(base, alias)
                available = path.is_file()
        else:
            alias = None
        if alias and available:
            from .documents import file_sha256
            if file_sha256(path) != alias['sha256']:
                raise ValueError('The canonical Blender scene no longer matches the legacy revision.')
    if not available:
        raise FileNotFoundError('File is unavailable')
    return path


def optional_number(value, name):
    if value in ('', None):
        return None
    if isinstance(value, bool):
        raise ValueError(f'{name} must be a nonnegative number')
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'{name} must be a nonnegative number') from None
    if not math.isfinite(result) or result < 0:
        raise ValueError(f'{name} must be a nonnegative number')
    return result


def project_status(state):
    """Report actual jobs, independently of human-edited channel labels."""
    jobs = state['jobs']
    counts = {status: sum(j['status'] == status for j in jobs)
              for status in ['running', 'queued', 'stopping', 'held']}
    from .runtime_wait import waiting as runtime_waiting
    runtime_waits=sum(j['status']=='queued' and runtime_waiting(j) for j in jobs)
    pending = sum(d['status'] == 'pending' for d in state['decisions'])
    from .communications import activity_scoped_request, pending_project_input
    waiting = sum(pending_project_input(state,d) for d in state['decisions'])
    latest = jobs[-1] if jobs else {}
    control = state.get('project_control', {})
    outcome = state.get('coordination_outcome', {})
    # A later direct manager task can make the last coordination conclusion stale.
    if outcome.get('at', '') < max((j.get('finished_at', j.get('created_at', '')) for j in jobs), default=''):
        outcome = {}
    outcome_job = outcome.get('job_id')
    current_plan_report = state.get('coordination_plan', {}).get('job_id') == outcome_job
    if state.get('app_version')==3 and outcome_job and (
            (outcome_job==latest.get('id') and latest.get('local_client_questions_only'))
            or (outcome.get('status')=='needs_input' and any(
                (d.get('origin_job_id')==outcome_job and 'applies_to' in d)
                or (current_plan_report and 'applies_to' not in d and activity_scoped_request(state,d))
                for d in state['decisions']))):
        outcome = {}
    pausing = control.get('last_action') == 'pause'
    if counts['stopping']:
        status, label = 'stopping', 'Stopping project'
        detail = 'Waiting for active agents to exit. Queued work has been cancelled.'
    elif pausing:
        if counts['running'] or not control.get('paused_at'):
            status, label = 'pausing', 'Pausing after current tasks'
            detail = f"{counts['running']} finishing · {counts['held']} held. Results will be saved; no new tasks will start."
        else:
            status, label = 'paused', 'Project paused'
            detail = f"No agents running · {counts['held']} held tasks. Ready for an app update; resume when you are ready."
            if state.get('app_version')==3:detail=f"No agents running · {counts['held']} held tasks. Saved work continues when you resume."
            framework = state.get('framework', {})
            if not framework.get('revision') or framework.get('aligned_revision') != framework['revision']:
                detail = f"No agents running · {counts['held']} held tasks. Review and align the project framework before resuming."
            elif framework.get('needs_coordination_review'):
                detail = f"No agents running · {counts['held']} held tasks. Resume starts an orchestrator priority review first."
    elif counts['running']:
        status, label = 'running', 'Project running'
        detail = f"{counts['running']} running · {counts['queued']} queued"
        if waiting:
            detail += f' · {waiting} awaiting your input'
    elif counts['queued']:
        status, label = 'queued', 'Project queued'
        label = 'Waiting for session access' if runtime_waits==counts['queued'] else label
        detail = (f"No model running · {runtime_waits} waiting for owner session access · {counts['queued']-runtime_waits} other queued tasks"
                  if runtime_waits else f"Not running yet · {counts['queued']} waiting for an agent slot")
    elif state.get('project_control', {}).get('last_action') == 'stop':
        status, label = 'stopped', 'Project stopped'
        detail = 'Not running · Saved progress is kept. Start when you are ready to continue.'
    elif latest.get('status') in {'failed', 'interrupted'}:
        status, label = latest['status'], 'Project needs attention'
        detail = 'Not running · The last task failed.' if status == 'failed' else 'Not running · The server interrupted the last session.'
    elif waiting:
        status, label = 'waiting', 'Waiting for your input'
        detail = f'Not running · {waiting} open decision' + ('s' if waiting != 1 else '')
        if outcome.get('summary'):
            detail += ' · ' + outcome['summary']
    elif outcome:
        status, label = {'blocked': ('blocked', 'Waiting on a prerequisite'),
                         'needs_input': ('waiting', 'Waiting for your input'),
                         'complete': ('idle', 'Project not running'),
                         'active': ('blocked', 'Project needs attention')}[outcome['status']]
        detail = outcome['summary']
        if outcome['status'] == 'active':
            detail += ' The orchestrator reported unfinished work but did not schedule a next task.'
    else:
        status, label = 'idle', 'Project not running'
        detail = 'This round has finished. Start again to continue.' if jobs else 'Start to ask the orchestrator to coordinate the next work.'
    if not pausing and not any(counts[k] for k in ('running','queued','stopping')) and control.get('last_action') != 'stop':
        from .coordination import summary as coordination_summary
        coordinated = coordination_summary(state)
        if coordinated:
            status,label,detail = coordinated['state'],coordinated['label'],coordinated['detail']
    busy = any(counts[key] for key in ['running', 'queued', 'stopping'])
    return {'state': status, 'label': label, 'detail': detail, **counts,
            'is_running': bool(counts['running'] or counts['stopping'] or status == 'pausing'),
            'can_start': not busy and not pausing, 'can_resume': status == 'paused',
            'can_pause': not pausing and not counts['stopping'] and bool(counts['running'] or counts['queued']),
            'can_stop': bool(counts['running'] or counts['queued'] or counts['held']),
            'pending_decisions': pending,'runtime_waiting':runtime_waits}


def channel_status(state, channel):
    """Observable task state; saved assessments never imply an agent is running."""
    jobs = state.get('guide_jobs', []) if channel == 'guide' else [j for j in state['jobs'] if j['channel'] == channel]
    counts = {status: sum(j['status'] == status for j in jobs)
              for status in ['running', 'queued', 'stopping', 'held']}
    pending = sum(d['channel'] == channel and d['status'] == 'pending' for d in state['decisions'])
    latest = jobs[-1] if jobs else {}
    active = next((j for j in jobs if j['status'] in {'running', 'stopping'}), None)
    pausing = channel != 'guide' and state.get('project_control', {}).get('last_action') == 'pause'
    if counts['stopping']:
        status, label, detail = 'stopping', 'Stopping', 'Waiting for the agent session to exit.'
    elif counts['running']:
        status = 'running'
        label = 'Finishing current task' if pausing else 'Working'
        detail = active.get('prompt', 'Agent task in progress.')
    elif counts['queued']:
        status, label, detail = 'queued', 'Queued', 'Waiting for an agent slot or an earlier task in this channel.'
        from .runtime_wait import waiting, reason
        queued=[j for j in jobs if j['status']=='queued']
        if queued and all(waiting(j) for j in queued):
            label,detail='Waiting for session access',reason(queued[0])
    elif counts['held']:
        status, label, detail = 'held', 'Held until resume', f"{counts['held']} saved tasks will start when you resume the project."
        framework = state.get('framework', {})
        if (not framework.get('revision') or framework.get('aligned_revision') != framework['revision']
                or framework.get('needs_coordination_review')):
            label, detail = 'Held for alignment', f"{counts['held']} saved tasks stay held until framework alignment and the orchestrator's priority review."
        elif any(j.get('framework_deferred') for j in jobs if j['status'] == 'held'):
            label, detail = 'Deferred by orchestrator', 'Deferred work stays saved until the orchestrator explicitly reprioritizes it.'
    elif pausing:
        status, label, detail = 'paused', 'Paused', 'No task running. Resume the project to continue.'
    elif pending:
        status, label, detail = 'waiting', 'Waiting for your input', f'{pending} open decisions; no agent task running.'
    elif latest.get('status') in {'failed', 'interrupted'}:
        status, label, detail = 'failed', 'Needs attention', latest.get('error') or 'The last session was interrupted. No task is running.'
    else:
        status, label = 'idle', 'Idle'
        detail = 'No coordination task running. Start a project round or message the orchestrator.' if channel == 'orchestrator' else 'No task assigned. The orchestrator or a message from you can start work.'
        if latest.get('status') == 'cancelled':
            detail = 'The previous task was stopped. No task is running in this channel.'
    if channel == 'guide' and status == 'idle':
        label, detail = 'Ready for questions', 'Information only. Project Guide does not change or resume project work.'
    report = next((m for m in reversed(state['chats'].get(channel, [])) if m['role'] == 'assistant' and
                   True), {})
    return {'state': status, 'label': label, 'detail': detail, **counts, 'pending_decisions': pending,
            'task_id': active.get('id') if active else None, 'model': active.get('model', '') if active else '',
            'report_at': report.get('at'), 'last_task_at': latest.get('finished_at') or latest.get('created_at')}


def status_fields(state):
    # Accounting/repair operations can encounter older incomplete job records.
    # A display projection must not prevent those authoritative writes.
    if any('status' not in j or 'channel' not in j for j in state['jobs']):
        state = {**state, 'jobs': [{'status': 'unknown', 'channel': 'orchestrator', **j} for j in state['jobs']]}
    status = project_status(state)
    if state.get('app_version') == 3 and not any(j['status'] in {'running','stopping'} for j in state['jobs']) and any(j.get('client_bound_reached') and j['status']=='held' for j in state['jobs']):
        status.update(state='waiting',label='Client resource boundary reached',can_start=False,can_resume=False,can_pause=False,
            detail='Saved work is held by your explicit session-time limit or stop time. Adjust Delegation & resources to permit more work, or keep it held.')
    if state.get('app_version') == 3 and state.get('is_example'):
        status.update(label='Read-only frozen sample',detail='Explore the evidence and Project Guide. Create a new project to execute work or record client decisions.',can_start=False,can_resume=False,can_pause=False,can_stop=False)
    return {'project_status': status, 'channel_status': {c: channel_status(state, c) for c in CHANNELS}}


class Workspace:
    def __init__(self, root: Path, skills_root=None):
        self.root = root.resolve()
        self.epoch = identifier()
        self.v3 = (self.root / 'state/v3.json').is_file()
        from .skills import SkillCatalog
        self.skills = SkillCatalog(self.root, skills_root)
        from .catalog_cache import CatalogCache
        self.catalog_cache = CatalogCache(self)

    def projects(self):
        result = []
        for entry in load_registry(self.root)['projects']:
            if self.v3 and entry.get('reference_only'):continue
            item = dict(entry)
            try:
                project_location(self.root, entry['slug'])
                item['available'] = True
            except (ValueError, OSError):
                item['available'] = False
            result.append(item)
        return result

    def create(self, slug, brief):
        brief = text(brief, 'Project brief')
        if any(p['slug'] == slug for p in self.projects()):
            raise ValueError('A project with that name already exists')
        resolve_project(self.root, slug)
        from .framework import initial
        self.mutate(slug, lambda s: s.update(brief=brief, framework=initial(brief)))
        return self.snapshot(slug)

    def location(self, slug):
        return project_location(self.root, slug)

    def _connect(self, slug):
        project = self.location(slug)
        directory = project / 'artifacts/webui'
        if not directory.resolve().is_relative_to(project) or not (directory / 'workspace.sqlite3').resolve().is_relative_to(project):
            raise ValueError('Workspace storage must remain inside the project')
        directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(directory / 'workspace.sqlite3', timeout=15)
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK (id=1), body TEXT NOT NULL)')
        from .live_store import schema
        with db:
            schema(db)
        return db, project

    def mutate(self, slug, operation):
        db, project = self._connect(slug)
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                row = db.execute('SELECT body FROM workspace WHERE id=1').fetchone()
                state = json.loads(row[0]) if row else self._initial(slug, project)
                from .live_store import overlay, save_views
                overlay(db, state)
                if row and state.get('owner_model_version')!=1:
                    raise ValueError('This is not an owner-model v3 workspace. V2 and earlier project states are not imported.')
                if self.v3:
                    from .v3_policy import initialize
                    initialize(state)
                before=json.dumps(state,sort_keys=True,allow_nan=False) if row else None
                result = operation(state)
                if before is not None and before==json.dumps(state,sort_keys=True,allow_nan=False):
                    return result
                state['version'] += 1
                state['updated_at'] = now()
                db.execute('INSERT OR REPLACE INTO workspace VALUES (1, ?)', (json.dumps(state, allow_nan=False),))
                save_views(db, state, flush=True)
            return result
        finally:
            db.close()

    def artifact_dates(self, slug, paths):
        """Keep first-registration dates separate from file and description edits.

        The initial catalog is a historical baseline: its original added dates are
        unknown. New paths observed afterwards get their first registration time.
        This index does not change workflow state or inflate project snapshots.
        """
        paths = set(paths)
        db, _ = self._connect(slug)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS artifact_dates '
                       '(path TEXT PRIMARY KEY, first_indexed_at TEXT NOT NULL, added_at TEXT)')
            def selected():
                rows = {}
                wanted = sorted(paths | {''})
                for offset in range(0, len(wanted), 400):
                    batch = wanted[offset:offset+400]
                    rows.update({p: (first, added) for p, first, added in db.execute(
                        'SELECT path,first_indexed_at,added_at FROM artifact_dates WHERE path IN ('+','.join('?' for _ in batch)+')', batch)})
                return rows
            rows = selected()
            if '' not in rows or paths - rows.keys():
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    initialized = db.execute("SELECT 1 FROM artifact_dates WHERE path = ''").fetchone()
                    at = now()
                    db.executemany('INSERT OR IGNORE INTO artifact_dates VALUES (?, ?, ?)',
                                   [(p, at, at if initialized else None) for p in paths])
                    db.execute('INSERT OR IGNORE INTO artifact_dates VALUES (?, ?, NULL)', ('', at))
                rows = selected()
            return {p: {'first_indexed_at': first, 'added_at': added,
                        'added_basis': 'catalog_registration' if added else None}
                    for p, (first, added) in rows.items() if p in paths}
        finally:
            db.close()

    def state_snapshot(self, slug):
        """One coherent canonical read plus durable progress; no view enrichment."""
        db, project = self._connect(slug)
        try:
            db.execute('BEGIN')
            row = db.execute('SELECT body FROM workspace WHERE id=1').fetchone()
            if row:
                state = json.loads(row[0])
                from .live_store import overlay, stamps
                overlay(db, state)
                state['sync'] = {**stamps(db), 'epoch': self.epoch, 'slug': slug}
        finally:
            db.close()
        if not row:
            self.mutate(slug, lambda state: None)
            return self.state_snapshot(slug)
        if state.get('owner_model_version')!=1:raise ValueError('This is not an owner-model v3 workspace. Create a fresh project.')
        return state

    def state_revision(self, slug):
        db, _ = self._connect(slug)
        try:
            row = db.execute("SELECT json_extract(v.body,'$.version'),s.revision FROM workspace_views v CROSS JOIN workspace_sync s WHERE v.id=1 AND s.id=1").fetchone()
        finally:
            db.close()
        if row is None:
            view, sync, _, _ = self.read_projection(slug)
            return view['version'], sync['progress_revision']
        return row

    def read_pass(self, slug):
        from .state_reads import StateReadPass
        return StateReadPass(self, slug)

    def execution_snapshot(self, slug):
        return self._prepare_snapshot(self.state_snapshot(slug), execution=True)

    def snapshot(self, slug, *, include_reading_data=False):
        return self._prepare_snapshot(self.state_snapshot(slug), include_reading_data=include_reading_data)

    def _prepare_snapshot(self, state, *, execution=False, include_reading_data=False):
        slug = state['slug']
        project = self.location(slug)
        state['chats'].setdefault('guide', [])
        state.setdefault('guide_jobs', [])
        from .framework import initial, snapshot_metadata
        state.setdefault('framework', initial(state.get('brief', '')))
        snapshot_metadata(state)
        from .requests import view as request_view
        for row in state['decisions']:
            row.setdefault('request_revision', 1)
            if not execution:
                row['request_view'] = request_view(state, row)
            if not execution and row.get('review_target'):
                from .framework import target_status
                row['review_target_status'] = target_status(state, row['review_target'])
        from .external import enrich_costs
        enrich_costs(state)
        if not execution:
            from .file_keys import enrich
            enrich(self, slug, state)
        state['path'] = str(project)
        if self.v3:
            from .administrative_actions import project_assessments, enrich_requests
            project_assessments(state)
            enrich_requests(state)
            from .requirement_amendments import snapshot as amendment_snapshot
            amendment_snapshot(state)
            from .outcomes import snapshot as outcome_snapshot
            from .framework import working_baseline
            if not execution:
                state['outcome_views'] = outcome_snapshot(state)
                state['framework_baseline'] = working_baseline(state)
            state['execution_model'] = 'outcomes'
            from .delegation import context as delegation_context, metrics as delivery_metrics
            if not execution:
                state['delegation_status'] = delegation_context(state)
                state['delivery_metrics'] = delivery_metrics(state)
            from .effort import context as effort_context
            if not execution:
                state['effort_status'] = effort_context(state)
        if self.v3:
            from .v3_policy import enrich
            enrich(state)
            state['app_root']=str(self.root)
            if not execution:
                from .delivery_readiness import snapshot as delivery_readiness
                state['delivery_readiness'] = delivery_readiness(state)
        state.update(status_fields(state))
        access = next((a for a in reversed(state['activity']) if a['title'] == 'Project file access verified'), None)
        failures = [j for j in state['jobs'] if (j.get('error') or '').startswith('Project file access failed')]
        failure = failures[-1] if failures else None
        if failure and (not access or failure.get('finished_at', '') > access['at']):
            state['file_access'] = {'status': 'failed', 'at': failure.get('finished_at'), 'detail': failure['error']}
        else:
            state['file_access'] = {'status': 'verified' if access else 'unverified',
                                    'at': access['at'] if access else None, 'detail': access['detail'] if access else ''}
        if self.v3 and not include_reading_data:
            for j in state.get('guide_jobs',[]):
                snap=j.pop('reading_snapshot',None)
                if snap:j.update(reading_as_of=snap['as_of'],reading_fingerprint=snap['project_fingerprint'])
        return state

    def read_projection(self, slug, *, after_activity=0, include_live=False, version=None):
        """Coherent small reads; only the first legacy read builds a projection."""
        from .live_store import ensure_views, stamps
        db, _ = self._connect(slug)
        try:
            db.execute('BEGIN')
            row = db.execute('SELECT body FROM workspace_views WHERE id=1').fetchone()
            if not row:
                db.rollback()
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    view = ensure_views(db)
                if view is None:
                    db.close()
                    self.mutate(slug, lambda state: None)
                    return self.read_projection(slug, after_activity=after_activity, include_live=include_live, version=version)
                db.execute('BEGIN')
                row = db.execute('SELECT body FROM workspace_views WHERE id=1').fetchone()
            view = json.loads(row[0])
            sync = {**stamps(db), 'epoch': self.epoch, 'slug': slug}
            patches, activity = [], []
            if include_live and version == view['version']:
                patches = [{'channel': c, 'id': identity, 'fields': json.loads(body)} for c, identity, body in
                           db.execute('SELECT channel,job_id,body FROM workspace_progress')]
                activity = [json.loads(body) for body, in db.execute('SELECT body FROM workspace_activity WHERE seq>? ORDER BY seq', (after_activity,))]
            return view, sync, patches, activity
        finally:
            db.close()

    def updates(self, slug, *, version=None, after_activity=0):
        from .v3_policy import resources
        from .v3_results import stale_reason
        view, sync, patches, activity = self.read_projection(slug, after_activity=after_activity, include_live=True, version=version)
        result = {'version': view['version'], 'sync': sync,
                  'catalog_revision': self.catalog_cache.peek_revision(slug, view['catalog'])}
        if version != view['version']:
            return result
        resource_state = view['resources']
        for patch in patches:
            target = next((j for j in resource_state[patch['channel']] if j['id'] == patch['id']), None)
            if target is not None:
                fields = dict(patch['fields'])
                target.setdefault('turn_usage', {}).update(fields.pop('turn_usage', {}))
                target.update(fields)
        result.update(project_status=view['project_status'], channel_status=view['channel_status'],
                      v3_resources=resources(resource_state), progress=patches, activity=activity,
                      result_freshness=[{'id': row['id'], 'stale_reason': stale_reason(view['evidence'], row, self.location(slug), display_cache=True)}
                                        for row in view['evidence'].get('result_packages', {}).values()])
        return result

    def record_progress(self, slug, job, fields=None, activity=None, *, channel='jobs'):
        from .live_store import record
        return record(self, slug, job, fields, activity, channel=channel)

    def _initial(self, slug, project):
        brief = ''
        state = {'schema': 3, 'owner_model_version':1, 'slug': slug, 'name': slug.replace('-', ' ').title(), 'brief': brief,
                 'version': 0, 'updated_at': now(),
                 'metrics': {'budget': None, 'actual': None, 'estimate': None,
                             'currency': 'USD', 'target_date': '',
                             'estimate_note': 'No estimate recorded.',
                             'updated_at': now()},
                 'chats': {c: [] for c in CHANNELS}, 'decisions': [], 'activity': [], 'jobs': [], 'external_records':{},
                 'requirements': [], 'milestones': [], 'parts': [], 'suggestions': [],
                 'source_plan': '',
                 'imported_at': now()}
        from .framework import initial
        state['framework'] = initial(brief)
        if self.v3:state.update(execution_model='outcomes',outcomes={},outcome_outbox=[],information_reviews=[])
        if self.v3:
            from .v3_policy import initialize
            initialize(state)
        return state

    def action(self, slug, action, data):
        def change(s):
            if self.v3 and action=='outcome.amendment.review':
                from .ownership import human_review
                return human_review(s,data)
            if self.v3 and action=='requirement.amendment.dismiss':
                from .requirement_amendments import dismiss
                return dismiss(s,data)
            if self.v3 and action=='requirement.amend':
                from .requirement_amendments import apply
                return apply(s,data,self.location(slug))
            if self.v3 and action in {'outcome.create','outcome.edit'}:
                from .outcomes import create,edit
                return (create if action=='outcome.create' else edit)(s,data)
            if action == 'framework':
                from .framework import action as framework_action
                result=framework_action(s, data, self.location(slug))
                if self.v3 and data.get('operation') in {'approve-proposal','approve','save-and-approve','align'} and s['jobs'] and s.get('project_control',{}).get('last_action')!='stop':
                    from .outcomes import stage
                    from .framework import content_hash
                    stage(s,'The client accepted this exact framework direction. Review the current accepted outcomes and requirements, '
                        'reconcile only affected work, and carry out useful execution autonomously. Preserve prior effort and scope history. '
                        'Do not ask for another execution-plan or internal funding approval.',trigger='framework_accepted',
                        identity='framework-accepted:'+str(s['framework']['revision'])+':'+content_hash(s['framework']['content']))
                return result
            elif action == 'artifact-metadata':
                from .design import relative_path, save_artifact
                path = safe_file(self.location(slug), relative_path(data.get('path')))
                if path.suffix.lower() not in ARTIFACT_EXTENSIONS:
                    raise ValueError('Unsupported artifact')
                return save_artifact(s, data, project=self.location(slug))
            elif action == 'method':
                if self.v3:raise ValueError('The Methods workflow is retired; use native Knowledge records.')
                from .design import method_action
                return method_action(s, data)
            elif action == 'sketchbook':
                from .sketchbook import action as sketchbook_action
                return sketchbook_action(s, data, self.location(slug))
            elif action == 'metrics':
                metric = {key: optional_number(data.get(key), key) for key in ['budget', 'actual', 'estimate']}
                if s['metrics'].get('actual_source') == 'external_records':
                    metric.update(actual_source='external_records',reported_actual=metric['actual'])
                currency = data.get('currency', 'USD').upper()
                if not re.fullmatch('[A-Z]{3}', currency):
                    raise ValueError('Use a three-letter currency code')
                target = data.get('target_date', '')
                if target:
                    date.fromisoformat(target)
                metric.update(currency=currency, target_date=target, estimate_note=str(data.get('estimate_note', ''))[:2000], updated_at=now())
                s['metrics'] = metric
                if metric.get('actual_source') == 'external_records':
                    from .external import recompute
                    recompute(s)
                event(s, 'orchestrator', 'Cost and schedule updated', 'Recorded by a human designer.')
            elif action == 'requirement':
                if data.get('id'):
                    row = next(r for r in s['requirements'] if r['id'] == data['id'])
                    if data.get('status') not in {'proposed', 'accepted', 'needs_review', 'retired'}:
                        raise ValueError('Invalid requirement status')
                    previous = row['status']
                    row['status'] = data['status']
                    row['reviewed_at'] = now()
                    row['reviewed_by'] = 'Human designer'
                    event(s, 'requirements', f"Requirement marked {data['status'].replace('_', ' ')}",
                          f"{row['text']}\n{previous.replace('_', ' ')} → {data['status'].replace('_', ' ')}. Recorded by a human designer.")
                else:
                    s['requirements'].append({'id': identifier(), 'text': text(data.get('text'), 'Requirement'),
                                              'verification': text(data.get('verification'), 'Verification'),
                                              'status': 'proposed', 'source': 'Human designer'})
                    event(s, 'requirements', 'Requirement proposed', s['requirements'][-1]['text'])
            elif action == 'milestone':
                if data.get('id'):
                    row = next(r for r in s['milestones'] if r['id'] == data['id'])
                    row['done'] = not row['done']
                else:
                    due = data.get('date', '')
                    if due:
                        date.fromisoformat(due)
                    outcome_key = str(data.get('outcome_key') or '')
                    if outcome_key and outcome_key not in s.get('outcomes', {}):
                        raise ValueError('Choose an existing outcome for this milestone.')
                    s['milestones'].append({'id': identifier(), 'title': text(data.get('title'), 'Milestone', 500),
                                            'date': due, 'outcome_key': outcome_key, 'done': False})
                event(s, 'planning', 'Schedule updated')
            elif action == 'decision':
                row = next(r for r in s['decisions'] if r['id'] == data.get('id'))
                if row['status'] != 'pending':
                    raise ValueError('This decision has already been answered')
                answer = text(data.get('answer'), 'Your response')
                from .requests import record_response
                record_response(s, row, answer, revision=data.get('revision'))
                s['chats'][row['channel']].append({'id': identifier(), 'role': 'human', 'text': f"Decision: {row['headline']}\n{answer}", 'at': now()})
                event(s, row['channel'], 'Human decision recorded', answer, 'decision')
                return row
            elif action == 'part':
                if not data.get('id'):
                    quantity = optional_number(data.get('quantity'), 'Quantity')
                    if quantity is None or quantity <= 0:
                        raise ValueError('Quantity must be greater than zero')
                    price = optional_number(data.get('unit_price'), 'Unit price')
                    currency = str(data.get('currency', 'USD')).upper()
                    if not re.fullmatch('[A-Z]{3}', currency):
                        raise ValueError('Use a three-letter currency code')
                    s['parts'].append({'id': identifier(), 'name': text(data.get('name'), 'Part name', 500),
                                       'url': str(data.get('url', ''))[:2000], 'specification': str(data.get('specification', ''))[:4000],
                                       'quantity': quantity, 'unit_price': price, 'currency': currency,
                                       'status': 'to_source', 'recorded_at': now()})
                    event(s, 'procuring', 'Part added to sourcing shortlist', data['name'])
                    return
                row = next(r for r in s['parts'] if r['id'] == data.get('id'))
                if data.get('status') not in {'to_source', 'shortlisted', 'purchased'}:
                    raise ValueError('Invalid sourcing status')
                row['status'] = data['status']
                row['recorded_at'] = now()
                event(s, 'procuring', f"{row['name']}: {row['status'].replace('_', ' ')}", 'Human-recorded status; this app does not place orders.')
            elif action == 'suggestion':
                if data.get('operation') in {'create', 'edit'}:
                    fields = {key: text(data.get(key), key, 4000 if key != 'title' else 500)
                              for key in ('title', 'reason')}
                    fields['reference'] = str(data.get('reference', ''))[:4000]
                    if data['operation'] == 'create':
                        request = text(data.get('request_id'), 'Submission identifier', 120)
                        previous = next((r for r in s['suggestions'] if r.get('request_id') == request), None)
                        if previous:
                            if any(previous[k] != v for k, v in fields.items()):
                                raise ValueError('This submission identifier belongs to another idea')
                            return previous
                        row = {**fields, 'id': identifier(), 'status': 'pending', 'channel': 'human',
                               'at': now(), 'revision': 1, 'request_id': request}
                        s['suggestions'].append(row)
                    else:
                        row = next(r for r in s['suggestions'] if r['id'] == data.get('id'))
                        if row.get('revision', 0) != data.get('expected_revision') or row.get('method_id'):
                            raise ValueError('This idea changed or became a method. Reopen it before editing.')
                        row.update(fields, revision=row.get('revision', 0) + 1)
                    event(s, 'research', 'Method idea saved', row['title'])
                    return row
                row = next(r for r in s['suggestions'] if r['id'] == data.get('id'))
                if data.get('status') not in {'saved_for_review', 'dismissed'}:
                    raise ValueError('Invalid suggestion status')
                row['status'] = data['status']
                event(s, 'research', 'Knowledge suggestion reviewed', row['title'])
            else:
                raise ValueError('Unknown action')
        return self.mutate(slug, change)

    def artifacts(self, slug):
        return self.catalog_cache.get(slug, force=True)['files']

    def method_publication(self, slug, record_id, data=None, *, candidate_id=None):
        from .design import MAX_KNOWLEDGE_NOTE_CHARS, publication_draft, get_method, method_digest
        import hashlib
        import os
        def prepare(s):
            draft = publication_draft(s, record_id, (data or {}).get('candidate_id') or candidate_id)
            path = self.root / 'knowledge' / draft['path']
            evidence = self.root / 'knowledge' / draft['evidence_path']
            if not all(p.resolve().is_relative_to(self.root / 'knowledge') for p in (path, evidence)):
                raise ValueError('Knowledge publication must stay in the shared library')
            body = path.read_text() if path.exists() else ''
            draft.update(previous_body=body, previous_hash=hashlib.sha256(body.encode()).hexdigest())
            return draft, path
        if data is None:
            return prepare(self.snapshot(slug))[0]
        body = data.get('body')
        if isinstance(body, str) and len(body) > MAX_KNOWLEDGE_NOTE_CHARS:
            raise ValueError(f'Reviewed knowledge note contains {len(body):,} characters; the limit is '
                             f'{MAX_KNOWLEDGE_NOTE_CHARS:,}. Shorten the note before publishing. Recorded uses are unchanged.')
        body = text(body, 'Reviewed knowledge note', MAX_KNOWLEDGE_NOTE_CHARS)
        if len(body) < MAX_KNOWLEDGE_NOTE_CHARS:
            body += '\n'
        request_id = text(data.get('request_id'), 'Publication identifier', 100)
        def publish(s):
            method = get_method(s, record_id)
            digest = hashlib.sha256(body.encode()).hexdigest()
            previous = method.get('publication', {})
            if previous.get('request_id') == request_id:
                if previous['body_hash'] != digest:
                    raise ValueError('This publication identifier was used for different content')
                return previous
            draft, path = prepare(s)
            if data.get('fingerprint') != method_digest(method) or data.get('previous_hash') != draft['previous_hash']:
                raise ValueError('The method or shared note changed. Reopen the publication preview before approving.')
            candidate = draft['revision_candidate']
            if candidate and data.get('candidate_revision')!=candidate['revision']:
                raise ValueError('The revision proposal changed. Reopen it before approving.')
            if not method.get('steps', '').strip() or not method.get('limitations', '').strip():
                raise ValueError('Record the procedure and its limitations before publishing reusable guidance')
            evidence = self.root / 'knowledge' / draft['evidence_path']
            evidence_body = draft['evidence_body']
            evidence_hash = hashlib.sha256(evidence_body.encode()).hexdigest()
            evidence.parent.mkdir(parents=True, exist_ok=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name('.' + identifier() + '.tmp')
            evidence_temporary = evidence.with_name('.' + identifier() + '.tmp')
            created = False
            try:
                evidence_temporary.write_text(evidence_body, encoding='utf-8')
                try:
                    # Never replace the evidence underlying a reviewed version.
                    os.link(evidence_temporary, evidence)
                    created = True
                except FileExistsError:
                    if evidence.is_symlink() or evidence.read_text(encoding='utf-8') != evidence_body:
                        raise ValueError('The reviewed evidence snapshot changed. Restore it before publishing.')
                temporary.write_text(body, encoding='utf-8')
                os.replace(temporary, path)
            except Exception:
                if created:
                    evidence.unlink(missing_ok=True)
                raise
            finally:
                temporary.unlink(missing_ok=True)
                evidence_temporary.unlink(missing_ok=True)
            record = {'path':draft['path'], 'body':body, 'at':now(), 'by':'Human designer', 'request_id':request_id,
                      'body_hash':digest, 'use_count':len(method['uses']), 'reviewed_revision':method['revision'],
                      'evidence_path':draft['evidence_path'], 'evidence_hash':evidence_hash,
                      'reviewed_fingerprint':draft['fingerprint'], 'task_count':draft['task_count']}
            if candidate:
                from .method_revisions import complete
                record['revision_candidate_id'] = candidate['id']
                complete(method, candidate, record)
            else:
                for other in method.get('revision_candidates', []):
                    if other['status']=='pending':
                        other.update(status='outdated', revision=other['revision']+1)
            method.setdefault('publication_history', []).append(record)
            method.update(publication=record, status='accepted', revision=method['revision'] + 1)
            event(s, 'designing', 'Method accepted into shared knowledge', method['title'], 'decision')
            return record
        return self.mutate(slug, publish)

    def deliver_method_revisions(self, slug):
        """Deliver saved proposals without starting model tasks; retries are idempotent."""
        from .method_revisions import propose
        for delivery in self.snapshot(slug).get('method_revision_outbox', []):
            if delivery['status']!='pending':
                continue
            try:
                p = delivery['proposal']
                self.mutate(p['project_slug'], lambda s:propose(s, p, source_slug=slug,
                    actor=delivery['actor'], job_id=delivery['job_id'], proposal_id=delivery['id']))
                status, error = 'delivered', ''
            except (ValueError, OSError) as exc:
                status, error = 'pending', str(exc)
            def acknowledge(s):
                row = next(r for r in s.get('method_revision_outbox', []) if r['id']==delivery['id'])
                if error and row.get('error')!=error:
                    event(s,'designing','Method revision delivery needs review',error,'error')
                row.update(status=status,error=error)
            self.mutate(slug, acknowledge)

    def deliver_knowledge(self,slug,*,reads=None):
        from .knowledge_actions import deliver
        try:return deliver(self,slug,reads=reads)
        except Exception as exc:
            self.__dict__.setdefault('knowledge_delivery_errors',{})[slug]=str(exc)[:2000]
            return 0

    def resources(self):
        docs = []
        for path in ([] if self.v3 else sorted((self.root / 'knowledge').rglob('*.md'))):
            if any(part in {'evidence', 'history'} for part in path.parts):
                continue
            try:
                body = safe_file(self.root / 'knowledge', str(path.relative_to(self.root / 'knowledge'))).read_text(errors='replace')
            except (OSError, ValueError):
                continue
            title = next((line.lstrip('# ').strip() for line in body.splitlines() if line.startswith('# ')), path.stem)
            docs.append({'title': title, 'path': str(path.relative_to(self.root / 'knowledge')), 'excerpt': body[:350]})
        skills = self.skills.list()
        if self.v3:
            from .physical_resources import PhysicalResources
            inventory,status=PhysicalResources(self.root).snapshot()
        else:
            inventory=read_json(self.root/'state/inventory.json',{'items':{},'external_sources':{}});status=None
        return {'knowledge': docs, 'skills': skills, 'skill_locations': self.skills.locations(), 'inventory': inventory,'inventory_status':status}

    def published_methods(self):
        if self.v3:return []
        rows = []
        for project in self.projects():
            if not project['available'] or not (self.location(project['slug'])/'artifacts/webui/workspace.sqlite3').exists():
                continue
            for method in self.snapshot(project['slug']).get('methods', []):
                p = method.get('publication')
                if p and not method.get('merged_into'):
                    rows.append({'project_slug':project['slug'],'method_id':method['id'],'key':method['key'],
                        'title':method['title'],'publication_id':p['request_id'],'published_hash':p['body_hash'],
                        'path':p['path']})
        return rows
