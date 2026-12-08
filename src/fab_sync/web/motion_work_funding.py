"""One exact human-authorized Booth 6 work grant, through the guarded state API.

No owner dispatch, automatic request response or modification of old jobs. This
is deliberately not a general-purpose ceiling override or an agent tool.
"""
from copy import deepcopy
import hashlib
import math

from . import effort
from .ownership import boundary, token
from .platform_handoffs import SLUG, MOTION_TASK, MOTION_KEY, _project, _job
from .workspace import identifier, now, event

REQUEST = '8df2451056e44008'
APPROVAL = '1bded321e9cd4d39'
APPROVAL_AT = '2026-10-31T00:31:46.572345+00:00'
APPROVAL_TEXT = 'Resume bounded digital update; authorize up to 40 additional minutes subject to recorded same-account authority'
LATEST_RESPONSE = 'f990488152204de1'
LATEST_TEXT_SHA256 = '14e0aff317ea8a155d9b5e804b0e27ad10b8cb296154c3e6708f89c14869187b'
LATEST_TASK = 'b67b5dc2ff4743e0'
OWNER = 'Motion build-readiness owner'
SESSION = '01a18e2f-d612-7ea3-9667-15856366a640'
CONSUMED = 2878.786679
ADDITIONAL = 2400
FIELDS = {'account_id', 'expected_account_revision', 'latest_task_id',
          'expected_scope_revision', 'expected_framework_revision',
          'expected_consumed_seconds', 'approval_request_id', 'approval_response_id',
          'expected_request_revision', 'expected_latest_response_id'}
STAGE = ('Conditional digital motion/camera-support drawing and fit/process update '
         'with editable sources and viewable exports. No repeat estimate or completed '
         'campaigns. Not a completion promise, manufacture release or verified fit. '
         'No purchasing, supplier contact, new measurements, fabrication, equipment/'
         'Mac operation or physical testing. Original scope and restrictions otherwise remain.')


def _read(state, record=None):
    account = state.get('effort_accounts', {}).get(MOTION_TASK)
    return {'applied': record is not None, 'record': deepcopy(record),
            'account': deepcopy(account), 'dispatch_created': False}


def read(state):
    """Read-back only; never initialize or change funding."""
    _project(state)
    return _read(state, state.get('motion_work_funding', {}).get(APPROVAL))


def apply(state, data, *, maximum=10800):
    """Atomic Workspace.mutate operation behind normal HTTP write/CSRF guards.

    All guards precede mutation. Exact repeated payload is a read-back, not a
    second grant, even after a later owner continuation. Changed payload rejects.
    """
    _project(state)
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError('Supply exact account, scope, consumption and saved approval guards.')
    if (data['account_id'] != MOTION_TASK or data['latest_task_id'] != LATEST_TASK
        or data['approval_request_id'] != REQUEST or data['approval_response_id'] != APPROVAL):
        raise ValueError('This operation implements only the saved Booth 6 digital-work approval.')
    for k in ('expected_account_revision', 'expected_scope_revision',
              'expected_framework_revision', 'expected_request_revision'):
        if type(data[k]) is not int or data[k] < 1:
            raise ValueError('Revision guards must be positive integers.')
    value = data['expected_consumed_seconds']
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('Consumed effort must be finite and explicit.')
    signature = token(data)
    saved = state.get('motion_work_funding', {}).get(APPROVAL)
    if saved:
        if saved.get('request_signature') != signature:
            raise ValueError('Approval already applied against other guards; read the existing record.')
        return _read(state, saved)

    account = state.get('effort_accounts', {}).get(MOTION_TASK)
    if not account or account.get('revision') != data['expected_account_revision']:
        raise ValueError('The effort account changed; read its current revision.')
    row = effort.check_scope(state, account)
    if (account.get('revision') != 1 or account.get('outcome_key') != MOTION_KEY
        or account.get('authorized_total_seconds') != 2880
        or account.get('policy', {}).get('revision_ceiling_seconds') != 2880
        or account.get('restricted_stage') != 'estimate_only'
        or account.get('funding_record_id') != '84f1d71de79a43d8'
        or account.get('restricted_cumulative_limit_seconds') != 2879.390527
        or account.get('max_turn_seconds') != 180):
        raise ValueError('Reconcile the current estimate-only account before applying work funding.')
    framework = state['framework']
    if (row['scope_revision'] != data['expected_scope_revision']
        or framework['revision'] != data['expected_framework_revision']
        or framework.get('aligned_revision') != framework['revision']):
        raise ValueError('The agreed framework or original scope changed.')
    if (row['owner'] != OWNER or row.get('session_id') != SESSION
        or row.get('goal_attainment') == 'achieved'):
        raise ValueError('Preserve the original unfinished outcome and owner session.')
    from .requirement_amendments import get
    if any(get(state, k).get('status') != 'accepted' for k in row['requirement_ids']):
        raise ValueError('Affected requirements must remain accepted.')
    prior = _job(state, LATEST_TASK)
    if (effort.latest(state, account)['id'] != LATEST_TASK
        or prior.get('effort_account_id') != MOTION_TASK
        or prior.get('thread_id') != SESSION
        or prior.get('outcome_scope_revision') != row['scope_revision']
        or prior.get('assigned_boundary') != boundary(row)):
        raise ValueError('Continue only the latest original-owner branch and unchanged boundary.')
    if (prior.get('status') not in {'complete', 'failed', 'interrupted', 'cancelled', 'rejected'}
        or prior.get('execution_unsettled') is not False or not prior.get('finished_at')):
        raise ValueError('The prior worker must have explicit terminal execution settlement.')
    if any(j.get('outcome_key') == MOTION_KEY and j.get('status') in effort.LIVE
           for j in state['jobs']):
        raise ValueError('A motion worker is active or held; do not revise a live allowance.')
    if any(d.get('outcome_key') == MOTION_KEY and d.get('status') == 'pending'
           for d in state.get('outcome_outbox', [])):
        raise ValueError('Reconcile pending motion delivery before funding.')
    if any(j.get('outcome_key') == MOTION_KEY and j.get('status') not in
           {'complete', 'failed', 'rejected', 'interrupted', 'cancelled'}
           for j in state.get('external_owner_jobs', {}).values()):
        raise ValueError('Reconcile external motion execution before funding.')
    spent = prior.get('budget_used', 0) + effort.elapsed(prior)
    if abs(spent - CONSUMED) > 0.000001 or abs(value - spent) > 0.000001:
        raise ValueError('Consumed effort changed; preserve and reassess the exact current amount.')
    decision = next((d for d in state['decisions'] if d['id'] == REQUEST), None)
    if (not decision or decision.get('request_revision') != data['expected_request_revision']
        or decision.get('request_state') == 'withdrawn'):
        raise ValueError('Read the current authorization request before application.')
    responses = decision.get('responses', [])
    if (not responses or responses[-1]['id'] != data['expected_latest_response_id']
        or responses[-1]['id'] != LATEST_RESPONSE
        or responses[-1].get('actor') != 'Human'
        or not isinstance(responses[-1].get('answer'), str)
        or hashlib.sha256(responses[-1]['answer'].encode()).hexdigest() != LATEST_TEXT_SHA256):
        raise ValueError('A newer or changed response requires explicit authority reconciliation.')
    approval = next((r for r in responses if r['id'] == APPROVAL), None)
    if not approval or any(approval.get(k) != v for k, v in
            {'revision': 2, 'actor': 'Human', 'at': APPROVAL_AT, 'answer': APPROVAL_TEXT}.items()):
        raise ValueError('The exact saved digital-work approval is unavailable.')
    total = math.floor(spent + ADDITIONAL)  # integer runtime cap; never round above approval
    if type(maximum) is not int or total > maximum:
        raise ValueError('The funded cumulative cap exceeds the configured runtime ceiling.')

    record_id, at = identifier(), now()
    before = deepcopy(account)
    record = {'id': record_id, 'account_id': MOTION_TASK, 'outcome_key': MOTION_KEY,
        'latest_task_id': LATEST_TASK, 'scope_revision': row['scope_revision'],
        'framework_revision': framework['revision'], 'requirement_tokens': deepcopy(account['requirement_tokens']),
        'owner': OWNER, 'session_id': SESSION, 'consumed_seconds': spent,
        'approved_additional_max_seconds': ADDITIONAL, 'authorized_total_seconds': total,
        'effective_remaining_seconds': total - spent, 'account_revision': 2,
        'revision_ceiling_seconds': total, 'approval_request_id': REQUEST,
        'approval': deepcopy(approval), 'latest_response': deepcopy(responses[-1]),
        'request_signature': signature, 'request_guards': deepcopy(data),
        'prior_account': before, 'stage': STAGE, 'created_at': at,
        'actor': 'Human via guarded motion-work-grant API', 'dispatch_created': False}
    policy = deepcopy(account['policy'])
    policy.update(reason='Exact saved human approval for one bounded digital-work update; not a completion estimate.',
                  revision_ceiling_seconds=total, review_after_seconds=0)
    account.setdefault('history', []).append({k: deepcopy(v) for k, v in before.items() if k != 'history'})
    account.update(revision=2, authorized_total_seconds=total, policy=policy,
        consumed_at_decision=spent, funding_record_id=record_id,
        work_stage_authority={'approval_id': APPROVAL, 'stage': STAGE, 'record_id': record_id},
        updated_at=at)
    for key in ('restricted_stage', 'restricted_cumulative_limit_seconds', 'max_turn_seconds'):
        account.pop(key, None)
    state.setdefault('motion_work_funding', {})[APPROVAL] = record
    event(state, 'orchestrator', 'Approved motion work allowance applied',
          'Same account/owner; consumed effort preserved; at most 2400 additional digital-work seconds; no dispatch.')
    return _read(state, record)
