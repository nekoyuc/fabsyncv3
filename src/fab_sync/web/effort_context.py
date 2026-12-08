"""Administrator-reviewed context reconciliation, without funding or dispatch.

Preview and apply bind the complete retained account and latest settled return.
Accepted requirement changes still need an explicit compatibility judgment; this
operation never infers that new product scope grants new operating authority.
"""
from copy import deepcopy
from datetime import datetime, timezone

from . import effort
from .administrative_actions import canonical, pins, _live, _spent
from .ownership import boundary, token
from .requirement_amendments import bindings, get as requirement, token as requirement_token
from .workspace import event, now, text


def preview(state, account_id):
    account = state.get('effort_accounts', {}).get(account_id)
    if not account:
        raise ValueError('Choose an existing effort account.')
    row = state['outcomes'].get(account['outcome_key'])
    if (not row or row['scope_revision'] != account['scope_revision']
            or boundary(row) != account['assigned_boundary']):
        raise ValueError('The owner, goal or assigned boundary changed; context reconciliation cannot amend it.')
    if _live(state, row['key']):
        raise ValueError('Reconcile active, pending, held or unsettled work before context maintenance.')
    job, spent = _spent(state, account)
    session = row.get('session_id')
    related = [j for j in state['jobs'] if j.get('effort_account_id') == account_id
               or j['id'] == account.get('legacy_task_id') or j['id'] == account_id]
    if (not session or not related or any(
            (j.get('session_id') or j.get('thread_id')) != session for j in related)):
        raise ValueError('The original owner session changed or is not recorded; do not replace it.')
    framework = state['framework']
    if (framework.get('aligned_revision') != framework['revision'] or framework.get('proposal')
            or framework.get('needs_coordination_review')):
        raise ValueError('Review and align the current framework before context reconciliation.')
    if account['framework_revision'] > framework['revision']:
        raise ValueError('The account context cannot be moved backwards.')
    current = bindings(state, row)
    if set(current) != set(account['requirement_tokens']):
        raise ValueError('The linked requirement set changed; context reconciliation cannot amend the boundary.')
    changes = {}
    for identity, content in current.items():
        req = requirement(state, identity)
        if req['status'] != 'accepted':
            raise ValueError('Every linked requirement must have current accepted scope.')
        old = account['requirement_tokens'][identity]
        if old != content:
            if old not in {requirement_token(r) for r in req.get('content_history', [])}:
                raise ValueError('The original requirement binding has no matching canonical history.')
            changes[identity] = {'from': old, 'to': content}
    preserved = {'account_id': account_id, 'account_revision': account['revision'],
        'outcome_key': row['key'], 'scope_revision': row['scope_revision'],
        'owner': row['owner'], 'session_id': session, 'latest_task_id': job['id'],
        'authorized_total_seconds': account['authorized_total_seconds'],
        'revision_ceiling_seconds': account['policy']['revision_ceiling_seconds'],
        'consumed_seconds': spent,
        'remaining_seconds': round(account['authorized_total_seconds'] - spent, 6)}
    if preserved['remaining_seconds'] < 0:
        raise ValueError('Consumed effort exceeds funding; context maintenance cannot change accounting.')
    delta = {'framework_revision': {'from': account['framework_revision'], 'to': framework['revision']},
             'requirement_tokens': changes}
    from .scope import binding, record_binding
    current_scope = binding(state, row)
    previous_scope = record_binding(state, account, row)
    delta['scope_binding'] = {'from': previous_scope, 'to': current_scope}
    guard = {'account': canonical(account), 'latest_task': canonical(job),
             'boundary': boundary(row), 'session_id': session,
             'framework': {k: framework.get(k) for k in ('revision', 'aligned_revision', 'content')},
             'requirement_tokens': current, 'preserved': preserved}
    return {'preview_token': token(canonical(guard)), 'preserved': preserved, 'delta': delta,
            'changes_required': bool(changes or previous_scope != current_scope or account['framework_revision'] != framework['revision']),
            'dispatch_created': False, 'funding_changed': False}


def prepare(state, data, project):
    fields = {'submission_id', 'account_id', 'expected_revision', 'expected_session_id',
              'expected_latest_task_id', 'expected_preview_token', 'reason',
              'compatibility_review', 'references', 'approval'}
    if not isinstance(data, dict) or set(data) != fields:
        raise ValueError('Supply only exact context-maintenance fields; no funding or accounting changes are permitted.')
    identity = text(data['submission_id'], 'Submission identifier', 100)
    signature = token(canonical(data))
    previous = state.get('effort_context_reconciliations', {}).get(identity)
    if previous:
        if previous['signature'] != signature:
            raise ValueError('This submission identifier was used for a different reconciliation.')
        return deepcopy(previous)
    view = preview(state, data['account_id'])
    p = view['preserved']
    if (type(data['expected_revision']) is not int or data['expected_revision'] != p['account_revision']
            or data['expected_session_id'] != p['session_id']
            or data['expected_latest_task_id'] != p['latest_task_id']
            or data['expected_preview_token'] != view['preview_token']):
        raise ValueError('The expected account revision, session, settled task or context changed; review a fresh preview.')
    if not view['changes_required']:
        raise ValueError('This account already binds the current accepted context.')
    reason = text(data['reason'], 'Maintenance rationale', 6000)
    review = text(data['compatibility_review'], 'Compatibility with the existing work-stage authority', 12000)
    approval = data['approval']
    if not isinstance(approval, dict) or set(approval) != {'actor', 'approved_at', 'source', 'instruction'}:
        raise ValueError('Attribute the specific human maintenance approval, separately from scope acceptance.')
    for key in approval:
        text(approval[key], 'Approval ' + key, 12000)
    try:
        at = datetime.fromisoformat(approval['approved_at'])
        if at.tzinfo is None or at > datetime.now(timezone.utc):
            raise ValueError()
    except ValueError:
        raise ValueError('Supply a timezone-aware, nonfuture human approval timestamp.') from None
    evidence = pins(state, data['references'], project)
    proposal = {'id': identity, 'signature': signature, 'account_id': data['account_id'],
        'status': 'proposed', 'created_at': now(), 'preview': view, 'reason': reason,
        'compatibility_review': review, 'references': deepcopy(data['references']),
        'evidence_pins': evidence, 'approval': deepcopy(approval)}
    proposal['proposal_digest'] = token(proposal)
    state.setdefault('effort_context_reconciliations', {})[identity] = proposal
    event(state, 'orchestrator', 'Effort context reconciliation prepared', reason)
    return deepcopy(proposal)


def apply(state, identity, data, project):
    if (not isinstance(data, dict) or set(data) != {'proposal_digest', 'confirm_context_only'}
            or data['confirm_context_only'] is not True):
        raise ValueError('Explicitly confirm only the exact reviewed context reconciliation.')
    record = state.get('effort_context_reconciliations', {}).get(identity)
    if not record or data['proposal_digest'] != record['proposal_digest']:
        raise ValueError('Review the exact saved context reconciliation proposal.')
    if record['status'] == 'applied':
        return deepcopy(record['receipt'])
    view = preview(state, record['account_id'])
    if view != record['preview']:
        raise ValueError('The account, funding, accounting, session or accepted context changed; prepare a fresh proposal.')
    if pins(state, record['references'], project) != record['evidence_pins']:
        raise ValueError('The reviewed evidence changed; prepare a fresh proposal.')
    account = state['effort_accounts'][record['account_id']]
    before = {k: deepcopy(v) for k, v in account.items() if k != 'history'}
    account.setdefault('history', []).append(before)
    account['revision'] += 1
    account['framework_revision'] = view['delta']['framework_revision']['to']
    account['scope_binding'] = deepcopy(view['delta']['scope_binding']['to'])
    account['requirement_tokens'] = bindings(state, state['outcomes'][account['outcome_key']])
    account['context_reconciliation_id'] = identity
    effort.check_scope(state, account)
    receipt = {'id': identity, 'kind': 'effort_context_reconciliation',
        'proposal_digest': record['proposal_digest'], 'applied_at': now(),
        'actor': 'Administrator applying attributed human maintenance approval',
        'approval': deepcopy(record['approval']), 'delta': deepcopy(view['delta']),
        **deepcopy(view['preserved']), 'previous_account_revision': before['revision'],
        'account_revision': account['revision'], 'dispatch_created': False, 'funding_changed': False,
        'restrictions_changed': False, 'evidence_pins': deepcopy(record['evidence_pins'])}
    record.update(status='applied', receipt=receipt)
    event(state, 'orchestrator', 'Effort context reconciled without funding or dispatch', record['reason'])
    return deepcopy(receipt)


def read(state, identity):
    record = state.get('effort_context_reconciliations', {}).get(identity)
    if not record:
        raise ValueError('Context reconciliation not found.')
    # File-catalog labels are read projections, never part of an immutable receipt.
    return {**canonical(deepcopy(record)),
            'current_account': canonical(deepcopy(state['effort_accounts'][record['account_id']]))}
