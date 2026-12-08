"""Bounded starting context with complete, immutable project-local source records."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from uuid import uuid4

from .documents import context_records
from .framework import context_record

DEFAULT_CONTEXT_MAX_CHARS = 200_000
MAX_CONTEXT_MAX_CHARS = 800_000  # Leave room below the App Server's per-input limit.


class ContextLimitError(ValueError):
    kind = 'context_limit'

    def __init__(self,message,diagnostics=None):
        super().__init__(message)
        self.diagnostics=diagnostics


def validate_budget(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 16_000 <= value <= MAX_CONTEXT_MAX_CHARS:
        raise ValueError(f'Agent context budget must be an integer from 16000 to {MAX_CONTEXT_MAX_CHARS} characters')
    return value


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def excerpt(value, limit=800):
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + '… [excerpt; complete record in context_sources]'
    return value


@dataclass(frozen=True)
class BuiltContext:
    text: str
    stats: dict
    manifest_path: str


def source_file(project: Path, relative: str) -> Path:
    """Resolve only published, manifest-listed task snapshots for read-only evidence."""
    parts = Path(relative).parts

    def reject(reason):
        raise ValueError(f'Saved context reference {relative!r} cannot be opened: {reason}')

    if (len(parts) != 5 or parts[:3] != ('artifacts', 'webui', '.context')
            or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}-[a-f0-9]{12}', parts[3])
            or not re.fullmatch(r'[a-z][a-z0-9_]*\.json', parts[4])):
        reject('use an exact published snapshot path')
    project = project.resolve()
    folder = project
    for part in parts[:-1]:
        folder = folder / part
        if folder.is_symlink():
            reject('snapshot directories must not be symbolic links')
    path = folder / parts[-1]
    manifest_path = folder / 'manifest.json'
    if path.is_symlink() or manifest_path.is_symlink():
        reject('snapshot files must not be symbolic links')
    if not path.resolve().is_relative_to(project):
        reject('the file leaves the project workspace')
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        reject('its task manifest is missing or invalid')
    if not isinstance(manifest, dict) or not isinstance(manifest.get('sources'), dict):
        reject('its task manifest is invalid')
    task = re.sub(r'[^a-zA-Z0-9_-]', '_', str(manifest.get('task_id', '')))[:64]
    if not task or parts[3].rsplit('-', 1)[0] != task:
        reject('its task identity does not match the manifest')
    if parts[-1] != 'manifest.json':
        record = manifest['sources'].get(parts[-1][:-5])
        if not isinstance(record, dict) or record.get('path') != relative:
            reject('the file is not listed in its task manifest')
    if not path.is_file():
        reject('the saved source file is missing')
    # Earlier exports have no hash. Their manifest and path checks still apply.
    if parts[-1] != 'manifest.json' and record.get('sha256'):
        if hashlib.sha256(path.read_bytes()).hexdigest() != record['sha256']:
            reject('the saved source no longer matches its recorded fingerprint')
    return path


def _export(project, job, sources):
    """Publish a complete directory at once; tasks never overwrite each other's files."""
    base = project
    for part in ('artifacts', 'webui', '.context'):
        base = base / part
        if base.is_symlink():
            raise ValueError('Agent context export directory must not be a symbolic link')
        base.mkdir(exist_ok=True)
    task = re.sub(r'[^a-zA-Z0-9_-]', '_', str(job.get('id', 'task')))[:64]
    destination = base / f'{task}-{uuid4().hex[:12]}'
    temporary = Path(tempfile.mkdtemp(prefix='.building-', dir=base))
    catalog = {}
    try:
        if callable(sources):
            sources=sources(lambda name:str((destination/(name+'.json')).relative_to(project)))
        for name, records in sources.items():
            body = encode(records)
            (temporary / f'{name}.json').write_text(body, encoding='utf-8')
            catalog[name] = {'path': str((destination / f'{name}.json').relative_to(project)),
                             'sha256': hashlib.sha256(body.encode('utf-8')).hexdigest(),
                             'characters': len(body),
                             'records': len(records) if isinstance(records, (dict, list)) else 1}
        manifest = {'task_id': job.get('id'), 'channel': job['channel'], 'sources': catalog,
                    'lookup': 'JSON objects are keyed by their saved keys; arrays have stable id/key fields where available. '
                              'jobs: filter by id; chats: channel then message id or zero-based index. '
                              'Read selected records with Python json.load rather than printing a whole large file. '
                              'These are immutable starting snapshots; project artifacts remain the source for newer file work.'}
        (temporary / 'manifest.json').write_text(encode(manifest), encoding='utf-8')
        temporary.rename(destination)
    except BaseException:
        shutil.rmtree(temporary)
        raise
    return catalog, str((destination / 'manifest.json').relative_to(project))


def build_v3_context(state, job, *, models, local_skills, knowledge_root,
                     max_chars=DEFAULT_CONTEXT_MAX_CHARS):
    """Publish context and its complete records in one immutable task bundle."""
    from .v3_context import prepare
    validate_budget(max_chars)
    project = Path(state['path'])
    records = {'as_of': state['updated_at'], 'brief': state.get('brief'),
               'framework': state.get('framework'), 'authority': state.get('authority'),
               'requirements': state['requirements'],
               'decisions': state['decisions'], 'outcomes': state.get('outcomes', {}),
               'action_conflicts': state.get('action_conflicts', {})}
    text='';stats={}
    def bundle(path):
        nonlocal text,stats
        body,details,stats=prepare(state,job,models=models,skills=local_skills,
            knowledge_root=knowledge_root,path=path,max_chars=max_chars)
        text=encode(body)
        needed={j['id'] for j in state['jobs'] if j['status'] in {'queued','running','held','stopping'}}
        needed.update(j['id'] for j in state['jobs'][-12:])
        needed.update(job.get('context_failure_ids',[]))
        jobs={j['id']:j for j in state['jobs'] if j['id'] in needed}
        jobs[job['id']]=job  # Includes the exact correction prompt of this attempt.
        return {'records':records,'context':body,'details':details,'jobs':jobs}
    sources, _ = _export(project, job, bundle)
    return BuiltContext(text=text, stats=stats,
                        manifest_path=sources['context']['path'])


def build_context(state, job, *, writable_roots, local_skills, models,
                  max_chars=DEFAULT_CONTEXT_MAX_CHARS):
    """Keep exact current instructions; replace growing history with summaries and sources.

    Character accounting uses the actual serialized text sent to turn/start, including
    source paths and size statistics. It does not pretend to estimate model token limits.
    """
    validate_budget(max_chars)
    channel = job['channel']
    jobs = state.get('jobs', [])
    # Guide conversations are private Q&A, never work instructions or handoffs.
    chats = {k: v for k, v in state.get('chats', {}).items() if k != 'guide'}
    catalog = [{k: m.get(k) for k in ('model', 'displayName', 'description', 'supportedReasoningEfforts')}
               for m in models]
    separate = ('requirements', 'milestones', 'decisions', 'parts', 'jobs', 'chats', 'external_records')
    sources = {key: state.get(key, {} if key in {'chats', 'external_records'} else []) for key in separate}
    sources['chats'] = chats
    sources.update(file_references=state.get('file_references', {}), artifact_descriptions=state.get('artifact_metadata', {}),
                   outcomes=state.get('outcomes',{}),information_reviews=state.get('information_reviews',[]),
                   outcome_amendments=state.get('outcome_amendments',{}),
                   framework=state.get('framework', context_record(state)),
                   coordination_plan=state.get('coordination_plan', {}),
                   coordination_history=state.get('coordination_history', []),
                   design_methods=state.get('methods', []), local_skills=local_skills,
                   requirement_amendments=state.get('requirement_amendments',{}),
                   published_methods=state.get('published_methods', []),
                   sketchbook=state.get('sketchbook', {'fragments': [], 'connections': []}),
                   available_models=catalog, project_documents=context_records(state))
    sources['project'] = {k: v for k, v in state.items()
                          if k not in {*separate, 'guide_jobs', 'channel_status', 'artifact_metadata', 'methods', 'sketchbook', 'framework','coordination_plan','coordination_history','file_references','published_methods','method_revision_outbox','owner_returns','external_owner_jobs','communication_alerts','delegation_plan','delegation_history','delegation_status','delivery_metrics','effort_accounts','effort_requests','effort_status'}}
    from .records import current_outcome, current_requirement, annotate
    sources['current_records'] = {
        'framework': context_record(state),
        'requirements': {r['id']: current_requirement(r) for r in sources['requirements']},
        'outcomes': {k: current_outcome(v) for k, v in sources['outcomes'].items()}}
    known_artifacts = set(sources['artifact_descriptions']) | {r['target'] for r in sources['file_references'].values() if r.get('kind')=='artifact'}
    artifact_currency = annotate([{'path': p} for p in sorted(known_artifacts)],
                                 sources['artifact_descriptions'], Path(state['path']))
    sources['artifact_currency'] = {r['path']: {k:v for k,v in r.items() if k != 'path'} for r in artifact_currency if r['superseded_by']}
    sources['file_references'] = {k:{**r, **sources['artifact_currency'].get(r.get('target'),{})} for k,r in sources['file_references'].items()}
    from .communications import context as communication_context
    sources['communications']=communication_context(state)
    from .delegation import context as delegation_context
    sources['delegation']=delegation_context(state)
    sources['delegation_history']=state.get('delegation_history',[])
    from .effort import context as effort_context
    sources['effort']=effort_context(state,job)
    sources['effort_history']={'accounts':state.get('effort_accounts',{}),'requests':state.get('effort_requests',{})}
    sources['communication_history']={k:state.get(k,{}) for k in ('owner_returns','external_owner_jobs','communication_alerts')}
    paths, manifest = _export(Path(state['path']).resolve(), job, sources)
    context = {'name': state['name'], 'brief': state['brief'], 'framework': context_record(state),
               'outcome':current_outcome(state.get('outcomes',{}).get(job.get('outcome_key'))),
               'assigned_boundary':job.get('assigned_boundary'),
               'writable_directory':job.get('writable_directory',state['path']),
               'task': job['prompt'], 'task_id':job.get('id'),'assigned_scope_revision':job.get('outcome_scope_revision'),
               'execution_authority':{'scheduler':'FabSync','native_turn_relay_supported':False,
                   'intake_route':'/api/projects/'+state['slug']+'/intake','codex_turn_id':job.get('codex_turn_id')},
               'on_completion':job.get('on_completion',{'action':'record_only','reason':''}),
               'execution_limits':{'max_account_effort_seconds':job.get('max_account_effort_seconds'),
                                   'model_turn_limit_seconds':job.get('model_turn_limit_seconds')},
               'review_for':job.get('review_for'),
               'role': job['role'], 'channel': channel, 'project_path': state['path'],
               'writable_roots': writable_roots, 'context_sources': paths,
               'context_manifest': manifest, 'required_reads': [],
               'authoritative_records': {'source':'current_records', 'policy':'Current projections preserve canonical IDs and accepted authority. Historical sources do not override current records; pending amendments remain proposals.'},
               'context_policy': 'This starting summary is incomplete. Read required_reads before acting, '
                                 'then select relevant full records from context_sources by exact ID/key/path. '
                                 'A missing inline record does not mean missing project work. '
                                 'All project files remain readable. Do not read the app SQLite database. '
                                 'Excerpts are labeled; source files preserve complete text and history.',
               'context_selection': {'human_direction': 'Latest 10 human messages in this channel and 3 per other channel.',
                                     'decisions': 'All pending and 20 latest answered decisions.',
                                     'history': '25 job summaries and pointers to 20 messages per included channel.',
                                     'artifacts': 'Up to 30 entries ranked by task text, channel and new report paths.'},
               'context_budget': {'max_chars': max_chars, 'sent_chars': 0}}

    focused=bool(job.get('v3'))
    inline_limit=max_chars
    if focused:
        from .coordination_context import INLINE_TARGET,inline
        context['requirements']=inline('requirements',[r for r in sources['requirements'] if r.get('status')!='retired'],job['prompt'])
        # Scope, current task and exact framework always fit before optional history.
        inline_limit=min(max_chars,max(INLINE_TARGET,len(encode(context))+12000))
        context['coordination_focus']='Use the current task, current scope and changed facts first. Complete records and history remain in context_sources. Read affected evidence before deciding; avoid rereading unrelated settled history. Prefer a version-checked coordination_patches response for changed entries.'
        context['context_selection'].update(history='10 recent job summaries; older records remain in sources.',
            decisions='Current requests, explicitly mentioned responses, and 6 older response summaries.')

    def fits():
        return len(encode(context)) <= inline_limit - 256  # Reserve final size-statistic digits.

    if not fits():
        raise ContextLimitError(f'Current task, project brief and shared framework exceed the {max_chars}-character context budget. '
                                f'No model turn started. Complete records: {manifest}. '
                                'Inspect the section sizes; move historical detail to exact source references. '
                                f'Current sections: { {k:len(encode(v)) for k,v in context.items() if len(encode(v))>1000} }.')

    offers = []
    def offer(key, value, *, fallback=None, required=None):
        if focused:
            from .coordination_context import inline
            value=inline(key,value,job['prompt'])
        offers.append((key, value, fallback, required))

    offer('communications',sources['communications'],required={'source':'communications','selection':'pending returns and external assignment receipts','reason':'Acknowledge owner returns, verify receipt of external assignments, and own the next project disposition.'})
    offer('delegation',sources['delegation'],required={'source':'delegation','selection':'current portfolio and precise dependencies','reason':'Choose coherent scopes and concurrent useful work; check only the inputs needed by each activity.'})
    offer('effort',sources['effort'],required={'source':'effort','selection':'current allowance, estimates and pending effort requests','reason':'Distinguish initial funding from completion expectations; preserve consumed effort and explicit authority.'})
    offer('coordination_plan', sources['coordination_plan'], required={'source':'coordination_plan',
        'selection':'current plan','reason':'Read prerequisite owners, open human actions and independently ready/deferred work before coordinating.'})
    offer('outcome_amendments',sources['outcome_amendments'],required={'source':'outcome_amendments',
        'selection':'pending goal amendments','reason':'Read exact base, exhausted alternatives and proposed boundary before assigner disposition.'})
    if state.get('execution_model')=='outcomes':
        offer('outcomes',sources['current_records']['outcomes'],required={'source':'current_records','selection':'all current outcome records','reason':'Read the current intended results and owner explanations, not just functional summaries.'})

    # Current human direction and scope take precedence over growing catalogs/history.
    human = []
    for channel, messages in chats.items():
        selected = [(i, m) for i, m in enumerate(messages) if m.get('role') == 'human'
                    and not (job.get('id') and m.get('job_id') == job['id'])
                    and not (job.get('outcome_key') and m.get('outcome_key') and m['outcome_key']!=job['outcome_key'])]
        for index, message in selected[-(10 if channel == channel else 3):]:
            item={'channel':channel,'index':index,**message}
            if focused:item['job_trigger']=next((j.get('trigger') for j in jobs if j['id']==message.get('job_id')),None)
            human.append(item)
    offer('human_direction', human, required={'source': 'chats', 'selection': [
        {'channel': m['channel'], 'index': m['index']} for m in human],
        'reason': 'Read these recent human instructions in full.'})
    requirements = [r for r in sources['requirements'] if r.get('status') != 'retired']
    if not focused:
        offer('requirements', requirements, required={'source': 'requirements', 'selection': 'all non-retired',
                                                      'reason': 'Read the saved scope constraints before acting.'})
    if focused:
        offer('requirement_amendments',[p for p in sources['requirement_amendments'].values() if p['status']=='pending'],
              required={'source':'requirement_amendments','selection':'pending amendments',
                        'reason':'Check existing exact-version amendment proposals before proposing another.'})
    decisions = sources['decisions']
    answered = sorted((d for d in decisions if d.get('status') != 'pending'),
                      key=lambda d: d.get('answered_at', d.get('at', '')))[-20:]
    from .requests import lifecycle
    current_requests = [d for d in decisions if d.get('status') == 'pending' or lifecycle(state, d) == 'submitted']
    selected_decisions = list({d['id']: d for d in [*current_requests, *answered]}.values())
    offer('decisions', selected_decisions, required={'source': 'decisions',
          'selection': [d['id'] for d in selected_decisions], 'reason': 'Read open questions and recent human answers.'})

    new_ids = set(job.get('review_result_ids', []))
    new_reports = [{**{k: j.get(k) for k in ('id', 'parent', 'channel', 'prompt', 'status', 'result_status',
                   'headline', 'summary', 'detail', 'error', 'error_kind', 'assignment_errors')}, 'new_result': True}
                   for j in jobs if j['id'] in new_ids]
    if new_ids:
        offer('manager_report_context', new_reports,
              fallback=[{k: r.get(k) for k in ('id', 'parent', 'channel', 'status', 'headline', 'new_result')}
                        for r in new_reports],
              required={'source': 'jobs', 'selection': sorted(new_ids),
                        'reason': 'Read these newly returned manager reports and instructions in full before coordinating.'})
    active = [j for j in jobs if j.get('status') in {'running', 'queued', 'held', 'stopping'}
              and j.get('id') != job.get('id')]
    offer('active_manager_tasks', [{k: j.get(k) for k in ('id', 'channel', 'outcome_key','owner_label','prompt', 'status', 'parent','runtime_wait')} for j in active],
          fallback=[{k: j.get(k) for k in ('id', 'channel', 'status', 'parent')} for j in active],
          required={'source': 'jobs', 'selection': [j['id'] for j in active],
                    'reason': 'Read active assignments before scheduling work that could overlap.'})
    offer('available_models', catalog, required={'source': 'available_models', 'selection': 'all',
                                               'reason': 'Use the actual model catalog when selecting a delegate model.'})
    offer('local_skills', local_skills, required={'source': 'local_skills', 'selection': 'relevant skills',
                                               'reason': 'Inspect the skill catalog before choosing a workflow.'})
    offer('project_documents', sources['project_documents'], required={'source': 'project_documents',
          'selection': 'relevant documents', 'reason': 'Find human document IDs, versions and exact source paths here.'})

    mentioned = set(re.findall(r'\b(?:DOC|IMG|MODEL|FILE)-[0-9]{3,}\b', job['prompt'].upper()))
    selected_keys = sorted(sources['file_references'], key=lambda k:(k not in mentioned,sources['file_references'][k].get('currency')=='superseded',k))[:30]
    offer('file_references', {k:sources['file_references'][k] for k in selected_keys},
          fallback={'source':paths['file_references']},
          required={'source':'file_references','selection':'keys cited by the task or human handoffs',
                    'reason':'Use app-assigned readable file keys with canonical titles and exact saved targets; never invent keys.'})
    offer('external_records', [{k:v for k,v in r.items() if k not in {'history','evidence_fingerprints'}}
          for r in sources['external_records'].values()], required={'source':'external_records',
          'selection':'relevant exchanges and evidence matches',
          'reason':'Check existing exchange IDs, revisions and human-confirmed facts before recording external evidence. Never duplicate a payment.'})
    for key in ('metrics', 'milestones', 'parts', 'source_plan', 'project_control', 'artifact_organization'):
        offer(key, state.get(key))
    supply = state.get('supply_view') or {}
    if supply.get('baskets') or supply.get('stock'):
        delivery = state.get('coordination_plan', {}).get('delivery') or {}
        milestone = delivery.get('milestone_key')
        baskets = sorted(supply.get('baskets', []), key=lambda basket: basket.get('milestone_id') != milestone)
        offer('supply_view', {'baskets': [
            {**{k: v for k, v in basket.items() if k not in {'records', 'lines'}},
             'lines': [{k: v for k, v in line.items() if k != 'records'} for line in basket['lines'][:16]]}
            for basket in baskets[:6]], 'stock': supply.get('stock', [])[:16]})

    # Returned reports appear in full at most once. History/chats point to their source records.
    recent = []
    for record in jobs[-25:]:
        item = {k: excerpt(record[k]) for k in ('id', 'parent', 'channel', 'role', 'trigger', 'status',
                'headline', 'created_at', 'started_at', 'finished_at', 'model', 'error', 'error_kind') if k in record}
        if record['id'] not in new_ids:
            item['summary'] = excerpt(record.get('summary', ''))
        recent.append(item)
    offer('recent_jobs', recent)
    channels = chats if channel == 'orchestrator' else {channel: [m for m in chats.get(channel, [])
        if not job.get('outcome_key') or m.get('outcome_key') in (None,job['outcome_key'])]}
    conversations = {}
    for channel, messages in channels.items():
        conversations[channel] = [
            {**{k: m[k] for k in ('id', 'job_id', 'role', 'at', 'headline') if k in m}, 'index': index,
             **({'text_excerpt': excerpt(m.get('text', ''), 400)}
                if not m.get('job_id') and m.get('role') != 'human' else {})}
            for index, m in list(enumerate(messages))[-20:]]
    offer('conversation', conversations.get(channel, []))
    if channel == 'orchestrator':
        offer('owner_conversations', {k: v for k, v in conversations.items() if k != channel})

    # Rank a small artifact selection using explicit paths, channel and task vocabulary.
    relevant = job['prompt'] + '\n' + '\n'.join(str(r.get('detail') or '') for r in new_reports)
    terms = set(re.findall(r'[\w-]{4,}', job['prompt'].lower()))
    metadata = sources['artifact_descriptions']
    def rank(item):
        path, record = item
        words = set(re.findall(r'[\w-]{4,}', (path + ' ' + str(record.get('title', '')) + ' ' + str(record.get('summary', ''))).lower()))
        return (100 if path in relevant else 0) + (-1000 if sources['artifact_currency'].get(path,{}).get('currency')=='superseded' and path not in relevant else 0) + (5 if f'/{channel}/' in '/' + path else 0) + len(terms & words)
    explicit_paths = {r['target'] for k,r in sources['file_references'].items() if k in mentioned and r.get('kind')=='artifact'}
    candidates = [(path,record) for path,record in metadata.items() if path in relevant or path in explicit_paths
                  or (record.get('role')!='history' and sources['artifact_currency'].get(path,{}).get('currency')!='superseded')]
    artifacts = {path:{**record, **sources['artifact_currency'].get(path,{})} for path,record in sorted(candidates, key=lambda item: (-rank(item), item[0]))[:30]}
    offer('artifact_descriptions', {path: {k: excerpt(v) for k, v in record.items()
          if k in {'title', 'summary', 'subjects', 'objects', 'questions', 'design_set', 'role', 'parent_report', 'relationships', 'currency', 'superseded_by'}}
          for path, record in artifacts.items()})
    offer('design_methods', [{k: excerpt(v, 400) for k, v in method.items()
          if k in {'key', 'id', 'title', 'problem', 'purpose', 'when_to_use', 'status', 'candidate_reason'}}
          for method in sources['design_methods']])
    offer('published_methods', sources['published_methods'])
    offer('method_revision_reviews', [{'method_id':m['id'],'candidate_id':r['id'],
        'publication_id':r['base_publication_id'],'revision':r['revision'],
        'reason':excerpt(r['proposals'][-1]['reason'],400),
        'proposed_change':excerpt(r['proposals'][-1]['change_summary'],400),
        'human_draft_saved':'draft_body' in r}
        for m in sources['design_methods'] for r in m.get('revision_candidates',[])
        if r['status']=='pending' and r['base_publication_id']==m.get('publication',{}).get('request_id')])
    offer('sketchbook', [{k: fragment.get(k) for k in ('id', 'text', 'subject', 'actor', 'references', 'url')}
                        for fragment in sources['sketchbook']['fragments'] if not fragment.get('archived')][-20:])

    # Reserve every mandatory pointer first. Large early sections cannot crowd out
    # references to later constraints, manager results or model/skill catalogs.
    context['required_reads'] = [required for _, _, _, required in offers if required]
    if not fits():
        raise ContextLimitError(f'Current instructions and required context references exceed the {max_chars}-character budget. '
                                f'No model turn started. Complete records: {manifest}.')
    for key, value, fallback, required in offers:
        context[key] = value
        if required:
            context['required_reads'].remove(required)
        if fits():
            continue
        if required:
            context['required_reads'].append(required)
        if fallback is None:
            del context[key]
        else:
            context[key] = fallback
            if not fits():
                del context[key]

    # Include the accounting in the measured text; iterate through digit-width changes.
    while True:
        body = encode(context)
        if context['context_budget']['sent_chars'] == len(body):
            break
        context['context_budget']['sent_chars'] = len(body)
    if len(body) > max_chars:
        raise ContextLimitError(f'Agent context exceeds its {max_chars}-character budget before turn/start.')
    stats = {'max_chars': max_chars, 'sent_chars': len(body),
             'source_chars': sum(p['characters'] for p in paths.values()),
             'required_reads': len(context['required_reads']), 'manifest_path': manifest}
    if focused:stats.update(inline_target_chars=inline_limit,selection='focused_coordination' if channel=='orchestrator' else 'focused_owner')
    return BuiltContext(body, stats, manifest)
