"""Explicit Booth 6 maintenance actions; never dispatch an owner or Mac operation.

Called only through the guarded application API. Legacy reconciliation requires
an exact saved human approval and optimistic guards. Connector tools are bound to
an active application job and expose status/prepare ONLY, not a shell or sender.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

from .workspace import identifier, now, text, event, safe_file
from .ownership import boundary, token
from .requirement_amendments import bindings, check_bindings, get
from . import effort

SLUG = 'auto-phone-booth-6'
MOTION_TASK = 'a24204cdaf884b74'
MOTION_KEY = 'motion-build-readiness'
APPROVAL_REQUEST = '14dfa5733d194c0d'
APPROVAL_RESPONSE = '660918d01c374f32'
APPROVAL_AT = '2026-10-30T21:01:16.248372+00:00'
APPROVAL_TEXT = "authorize up to three minutes for the SAME owner’s estimate-only work. identify shared capabilities and dependencies related to other owners, let the orchestartor judge and decide how to manage, communicate and reconcile these overlapping scopes. partial independent tasks within the same owner's scope should be given more allowance to continue."
INFORMATION_RESPONSE = 'f21c2259ffb943a7'
INFORMATION_AT = '2026-10-30T21:50:35.359499+00:00'
INFORMATION_SHA256 = '8ee0dba193a6d7f2fd8d2eca67c5e8f89f61b82b50b34000774d64eb76e34583'
ASSESSMENT_JOB = 'a94a8813688b4d5a'
ASSESSMENT_PATH = 'artifacts/coordination/platform-response-assessment-2026-10-30/assessment.json'
ASSESSMENT_REASON = 'Assessed the exact candidate-only reply; no funding was applied and no new approval or allowance was granted. Preserve the original 180-second estimate-only authority.'
REMOTE_TASK = 'MAC-BOOTH6-NATIVE-PHOTO-BUILD-20261030-01'
NATIVE_KEY = 'native-photo-mac-validation'
NATIVE_ACCOUNT = '84454db400c94791'
CONNECTOR = 'artifacts/coordination/mac-connector/'
# Pin the human-registered helper. Never execute mutable project Python from an API.
HELPER_SHA256 = '57f7dea99886c40f0ab956b1ea4ee95aa0ede389897bcda8ef3f10ad73ab6a01'
ESTIMATE_INSTRUCTIONS = (
    'HUMAN-AUTHORIZED ESTIMATE ONLY; maximum 180 additional seconds, not implementation. '
    'Use the existing saved motion report/checkpoint. Return the useful independent '
    'remaining min/max elapsed effort, confidence, assumptions, missing inputs and '
    'shared provider/consumer boundaries for orchestrator arbitration. No new '
    'investigation, sourcing, calculations, drawings, tests, implementation, host '
    'or physical work. Preserve the same owner, goal, session and consumed effort. '
    'Do not continue automatically; return the estimate to the orchestrator.\n\n')


def _project(state):
    if state.get('slug') != SLUG:
        raise ValueError('This maintenance route is restricted to Booth 6.')


def _job(state, identity):
    j = next((j for j in state['jobs'] if j['id'] == identity), None)
    if j is None:
        raise ValueError('Choose an existing recorded task.')
    return j


def reconcile_legacy_estimate(state, data, *, maximum=10800):
    """Audited/idempotent human API operation. Creates no job/outbox/dispatch.

    The original job and outcome are not edited. A separate record links the
    legacy root to a restricted account. Current accepted photo requirement
    bindings are recorded; original historical bindings remain on the old job.
    """
    _project(state)
    fields = {'task_id', 'expected_scope_revision', 'expected_framework_revision',
              'expected_consumed_seconds', 'approval_request_id', 'approval_response_id',
              'expected_request_revision', 'expected_latest_response_id'}
    if not isinstance(data, dict) or set(data) != fields:
        raise ValueError('Provide exact legacy task, scope, consumption and approval guards.')
    if data['task_id'] != MOTION_TASK or data['approval_request_id'] != APPROVAL_REQUEST or data['approval_response_id'] != APPROVAL_RESPONSE:
        raise ValueError('This route implements only the saved Booth 6 estimate-only approval.')
    original = _job(state, MOTION_TASK)
    row = state['outcomes'].get(MOTION_KEY)
    if not row or original.get('outcome_key') != MOTION_KEY:
        raise ValueError('Original motion outcome is unavailable.')
    if type(data['expected_scope_revision']) is not int or data['expected_scope_revision'] != row['scope_revision'] or original.get('outcome_scope_revision') != row['scope_revision']:
        raise ValueError('Reconcile the current assigned scope before funding.')
    if type(data['expected_framework_revision']) is not int or data['expected_framework_revision'] != state['framework']['revision'] or original.get('framework_revision') != state['framework']['revision'] or state['framework'].get('aligned_revision') != state['framework']['revision']:
        raise ValueError('Reconcile the current agreed framework before funding.')
    if row.get('session_id') != (original.get('thread_id') or original.get('session_id')):
        raise ValueError('Preserve the original owner session when reconciling legacy funding.')
    if boundary(row) != original.get('assigned_boundary') or row.get('goal_attainment') == 'achieved':
        raise ValueError('Keep the original unfinished owner boundary unchanged.')
    if original['status'] in effort.LIVE or original.get('execution_unsettled') or not original.get('finished_at'):
        raise ValueError('The legacy task must be settled and ended.')
    if any(j.get('outcome_key') == MOTION_KEY and j['id'] != MOTION_TASK for j in state['jobs']):
        raise ValueError('A later motion task exists; reconcile that branch instead of the legacy root.')
    if any(d.get('outcome_key') == MOTION_KEY and d.get('status') == 'pending' for d in state.get('outcome_outbox', [])):
        raise ValueError('Reconcile outstanding motion deliveries before funding.')
    if any(d.get('outcome_key') == MOTION_KEY and d.get('status') not in {'complete','failed','rejected','interrupted'} for d in state.get('external_owner_jobs', {}).values()):
        raise ValueError('Reconcile external motion execution before funding.')
    if original.get('effort_limit_seconds') != 2700 or original.get('effort_account_id'):
        raise ValueError('This route is for the original unconverted 2700-second legacy grant.')
    spent = original.get('budget_used', 0) + effort.elapsed(original)
    expected = data['expected_consumed_seconds']
    if type(expected) not in {float, int} or not math.isfinite(expected) or abs(expected - spent) > 0.000001 or abs(spent - 2699.390527) > 0.000001:
        raise ValueError('Consumed effort changed; preserve the recorded cumulative elapsed amount.')
    decision = next((d for d in state['decisions'] if d['id'] == APPROVAL_REQUEST), None)
    if not decision or type(data['expected_request_revision']) is not int or data['expected_request_revision'] != decision.get('request_revision'):
        raise ValueError('Approval request changed; read its current instructions and responses.')
    if decision.get('request_state') == 'withdrawn':
        raise ValueError('The authorization request was withdrawn; reconcile it before funding.')
    responses = decision.get('responses', [])
    if not responses or responses[-1]['id'] != data['expected_latest_response_id']:
        raise ValueError('A newer response must be assessed before funding.')
    # No NLP-derived authority: pin the exact explicit original approval and its
    # known subsequent confirmation. Further messages require a new assessment.
    if responses[-1]['id'] == INFORMATION_RESPONSE:
        latest = responses[-1]
        if ([r['id'] for r in responses] != [APPROVAL_RESPONSE, '83c6792eebd24329', INFORMATION_RESPONSE]
            or any(latest.get(k) != v for k,v in {'at':INFORMATION_AT,'actor':'Human','revision':4}.items())
            or not isinstance(latest.get('answer'),str)
            or hashlib.sha256(latest['answer'].encode()).hexdigest() != INFORMATION_SHA256):
            raise ValueError('The informational reply changed; reconcile the current authority context.')
        if not any(a.get('job_id')==ASSESSMENT_JOB and a.get('response_at')==INFORMATION_AT
                   and a.get('action')=='refresh' and a.get('reason')==ASSESSMENT_REASON
                   and any(r.get('kind')=='artifact' and r.get('target')==ASSESSMENT_PATH for r in a.get('references',[]))
                   for a in decision.get('assessments',[])):
            raise ValueError('The exact informational reply requires its recorded orchestrator assessment before funding.')
    elif responses[-1]['id'] not in {APPROVAL_RESPONSE, '83c6792eebd24329'}:
        raise ValueError('A newer human response needs explicit reconciliation.')
    confirmation = next((r for r in responses if r['id']=='83c6792eebd24329'), None)
    if confirmation and any(confirmation.get(k)!=v for k,v in {'answer':'approve','at':'2026-10-30T21:14:39.646369+00:00','actor':'Human','revision':2}.items()):
        raise ValueError('The saved confirmation changed; reconcile human authority.')
    approval = next((r for r in responses if r['id'] == APPROVAL_RESPONSE), None)
    if not approval or approval.get('at') != APPROVAL_AT or approval.get('actor') != 'Human' or approval.get('revision') != 1 or approval.get('answer') != APPROVAL_TEXT:
        raise ValueError('The exact explicit human estimate-only approval is unavailable.')
    for identity in row.get('requirement_ids', []):
        if get(state, identity).get('status') != 'accepted':
            raise ValueError('Affected requirements must retain an accepted current baseline.')
    current_bindings = bindings(state, row)
    signature = token({'request': data, 'boundary': boundary(row), 'requirements': current_bindings})
    saved = state.get('legacy_estimate_funding', {}).get(MOTION_TASK)
    if saved:
        if saved['request_signature'] != signature:
            raise ValueError('Funding already recorded against different context; do not add time twice.')
        return deepcopy(saved)
    if MOTION_TASK in state.get('effort_accounts', {}):
        raise ValueError('An existing account must not be replaced.')
    if 2880 > maximum:
        raise ValueError('The cumulative grant exceeds the configured runtime hard ceiling.')
    record_id = identifier()
    account = {'id': MOTION_TASK, 'outcome_key': MOTION_KEY, 'scope_revision': row['scope_revision'],
        'framework_revision': state['framework']['revision'], 'assigned_boundary': boundary(row),
        'requirement_tokens': current_bindings, 'revision': 1, 'authorized_total_seconds': 2880,
        'policy': {'purpose': 'initial_allowance', 'reason': 'Exact human legacy estimate-only reconciliation; no implementation grant or owner completion estimate.',
                   'estimate': None, 'revision_ceiling_seconds': 2880, 'review_after_seconds': 0},
        'legacy_task_id': MOTION_TASK, 'consumed_at_decision': spent,
        'restricted_stage': 'estimate_only', 'restricted_cumulative_limit_seconds': spent + 180,
        'max_turn_seconds': 180, 'funding_record_id': record_id, 'created_at': now(), 'history': []}
    record = {'id': record_id, 'task_id': MOTION_TASK, 'account_id': MOTION_TASK,
        'outcome_key': MOTION_KEY, 'owner': row['owner'], 'session_id': row.get('session_id'),
        'consumed_seconds': spent, 'historical_total_seconds': 2700,
        'authorized_additional_seconds': 180, 'authorized_total_seconds': 2880,
        'effective_remaining_seconds': 180, 'turn_cap_seconds': 180,
        'restricted_stage': 'estimate_only', 'request_signature': signature,
        'approval': deepcopy(approval), 'latest_response_id': responses[-1]['id'],
        'framework_revision': state['framework']['revision'], 'scope_revision': row['scope_revision'],
        'requirement_tokens': current_bindings, 'historical_requirement_tokens': deepcopy(original.get('requirement_tokens')),
        'created_at': now(), 'actor': 'Human via guarded legacy-estimate API',
        'dispatch_created': False, 'continuation': {'continues_task_id': MOTION_TASK,
            'effort_limit_seconds': 180, 'effort_plan': None, 'expected_scope_revision': row['scope_revision']}}
    state.setdefault('effort_accounts', {})[MOTION_TASK] = account
    state.setdefault('legacy_estimate_funding', {})[MOTION_TASK] = record
    event(state, 'orchestrator', 'Legacy estimate allowance reconciled',
          'Same motion owner; 2699.390527 seconds preserved; at most 180 estimate-only seconds; no dispatch.')
    return deepcopy(record)


def _actor(state, identity):
    _project(state)
    job = _job(state, identity)
    if job.get('status') != 'running' or job.get('framework_revision') != state['framework']['revision']:
        raise ValueError('The connector caller is not a current running application job.')
    if job.get('channel') != 'orchestrator' and job.get('outcome_key') != NATIVE_KEY:
        raise ValueError('Connector preparation belongs only to Booth 6 coordination or its native software owner.')
    if job.get('outcome_key') and job.get('outcome_scope_revision') != state['outcomes'][NATIVE_KEY]['scope_revision']:
        raise ValueError('The calling owner scope changed.')
    check_bindings(state, job.get('requirement_tokens'))
    return job


def _plain_file(project, relative):
    if not isinstance(relative,str) or Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise ValueError('Use an existing project-relative input file.')
    root = Path(project).resolve()
    for part in Path(relative).parts:
        root = root / part
        if root.is_symlink():
            raise ValueError('Connector inputs cannot traverse symbolic links.')
    return safe_file(project, relative)


def connector_request(state, data, project):
    """Status or pure preparation. No helper execution, mailbox writes or send.

    This deliberately does not expose submit/followup/cancel, arbitrary commands,
    URLs, destinations, credentials or direct database operations.
    """
    if not isinstance(data, dict) or data.get('operation') not in {'status', 'prepare'}:
        raise ValueError('Connector interface supports status and preparation only; no transmission.')
    actor = _actor(state, data.get('actor_task_id'))
    base = {'operation', 'actor_task_id'}
    extra = {'task_id', 'message_path', 'message_sha256', 'attachments', 'effort_seconds',
             'expected_scope_revision', 'expected_account_revision'}
    if set(data) != (base if data['operation'] == 'status' else base | extra):
        raise ValueError('Unexpected connector parameters.')
    helper = _plain_file(project, CONNECTOR + 'remote_inbox.py')
    if hashlib.sha256(helper.read_bytes()).hexdigest() != HELPER_SHA256:
        raise ValueError('Registered connector helper changed; maintainer verification is required.')
    projection_path = _plain_file(project, CONNECTOR + 'status.json')
    if projection_path.stat().st_size > 2_000_000:
        raise ValueError('Connector status projection exceeds the bounded interface.')
    projection = json.loads(projection_path.read_text())
    hosts = [h for h in projection.get('hosts', []) if h.get('id') == 'booth6-mac']
    if len(hosts) != 1:
        raise ValueError('The registered Booth 6 host is not uniquely available.')
    host = hosts[0]
    route = host.get('routes', {}).get('operations', {})
    if route.get('thread_id') != '01a183f7-112f-76b0-a5a1-6d35d5054180' or 'automated-capture' not in route.get('outcomes', []):
        raise ValueError('Registered connector route changed; reconcile it before preparation.')
    tasks = [t for t in projection.get('tasks', []) if t.get('id') == REMOTE_TASK]
    if len(tasks) > 1:
        raise ValueError('Connector task projection is ambiguous.')
    external = state.get('external_owner_jobs', {}).get(REMOTE_TASK)
    seen = host.get('last_seen')
    age = max(0, datetime.now(timezone.utc).timestamp() - seen) if type(seen) in {int, float} and math.isfinite(seen) else None
    status = {'observed_at': now(), 'projection_updated_at': projection.get('updated_at'),
        'evidence_limit': 'Saved connector projection, not proof of execution or current queue absence.',
        'host': 'booth6-mac', 'route': 'operations', 'heartbeat_age_seconds': age,
        'heartbeat_fresh': age is not None and age <= 60,
        'task_id': REMOTE_TASK, 'mailbox_status': tasks[0].get('status') if tasks else None,
        'external_assignment_status': external.get('status') if external else None,
        'transmitted': False, 'registered': False}
    if data['operation'] == 'status':
        saved=state.get('connector_submissions',{}).get(REMOTE_TASK)
        status['submission']=deepcopy(saved) if saved else None
        return status
    if data['task_id'] != REMOTE_TASK or tasks or external:
        raise ValueError('Reconcile the exact existing task/envelope/receipt before preparing another delivery.')
    row = state['outcomes'][NATIVE_KEY]
    account = state.get('effort_accounts', {}).get(NATIVE_ACCOUNT)
    if not account or account['outcome_key'] != NATIVE_KEY or type(data['expected_account_revision']) is not int or data['expected_account_revision'] != account['revision']:
        raise ValueError('The native effort account changed or is unavailable.')
    if type(data['expected_scope_revision']) is not int or data['expected_scope_revision'] != row['scope_revision']:
        raise ValueError('The native source scope changed.')
    effort.check_scope(state, account)
    prior = effort.latest(state, account)
    if not prior or prior.get('execution_unsettled'):
        raise ValueError('Native account consumption must be settled before preparation.')
    if prior['status'] in effort.LIVE:
        if prior['id'] != actor['id'] or prior['status'] != 'running':
            raise ValueError('Only the current native owner can prepare against its running allowance.')
        from .connector_submission import remaining_allowance
        remaining = remaining_allowance(state, actor)
    else:
        remaining = account['authorized_total_seconds'] - prior.get('budget_used', 0) - effort.elapsed(prior)
    limit = data['effort_seconds']
    if type(limit) is not int or not 1 <= limit <= remaining:
        raise ValueError('Preparation must use the existing remaining allowance, not a new grant.')
    message_file = _plain_file(project, data['message_path'])
    directory = Path(actor['writable_directory']).resolve()
    if not message_file.is_relative_to(directory):
        raise ValueError('Instructions must be inside the calling job writable directory.')
    if message_file.stat().st_size > 96_000:
        raise ValueError('Task instructions exceed the bounded preparation interface.')
    message_bytes = message_file.read_bytes()
    if hashlib.sha256(message_bytes).hexdigest() != data['message_sha256']:
        raise ValueError('Task instructions changed before preparation.')
    message = message_bytes.decode('utf-8')
    if not 1 <= len(message.strip()) <= 24000:
        raise ValueError('Task instructions must contain 1–24000 characters.')
    attachments = data['attachments']
    if not isinstance(attachments, list) or any(not isinstance(x,str) for x in attachments) or len(attachments) > 8 or len(set(attachments)) != len(attachments):
        raise ValueError('Use at most eight distinct project-relative attachments.')
    refs = []
    for relative in attachments:
        f = _plain_file(project, relative)
        if not 0 < f.stat().st_size <= 2 * 1024**3:
            raise ValueError('Attachment size is outside connector limits.')
        h = hashlib.sha256()
        with f.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(chunk)
        refs.append({'path': relative, 'size': f.stat().st_size, 'sha256': h.hexdigest()})
    packet = {'task_id': REMOTE_TASK, 'host': 'booth6-mac', 'route': 'operations',
        'route_category': 'automated-capture', 'outcome_key': NATIVE_KEY,
        'scope_revision': row['scope_revision'], 'framework_revision': state['framework']['revision'],
        'requirement_tokens': bindings(state, row), 'account_id': NATIVE_ACCOUNT,
        'account_revision': account['revision'], 'remaining_seconds': remaining,
        'effort_seconds': limit, 'integration_reserve_seconds': remaining - limit,
        'message_path': data['message_path'], 'message_sha256': data['message_sha256'], 'attachments': refs,
        'outcome_status': row['status'], 'transmission_allowed': False,
        'stop': 'Preparation is not dispatch authority. Preserve human deferral; reconcile this packet against current context before any later supported transmission.'}
    from .connector_submission import submission_pin
    return {'status': status, 'preparation': packet, 'preparation_sha256': token(packet),
            'submission_sha256': submission_pin(packet, actor['id']),
            'transmitted': False, 'registered': False}
