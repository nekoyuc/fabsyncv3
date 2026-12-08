"""Reassess retained effort against accepted scope without granting or dispatching work."""
from copy import deepcopy

from . import effort, scope
from .administrative_actions import canonical, pins, _live, _spent
from .ownership import boundary, token
from .requirement_amendments import check_bindings
from .workspace import event, now, text


def preview(state, account_id):
    account = state.get('effort_accounts', {}).get(account_id)
    if not account:
        raise ValueError('Choose an existing effort account.')
    row = state.get('outcomes', {}).get(account['outcome_key'])
    if (not row or row['scope_revision'] != account['scope_revision']
            or boundary(row) != account['assigned_boundary']):
        raise ValueError('Reconcile the changed owner boundary through its dedicated scope review first.')
    if _live(state, row['key']):
        raise ValueError('Reconcile only settled owner work, with no pending, held or unsettled execution.')
    framework = state['framework']
    if (not framework.get('revision') or framework.get('aligned_revision') != framework['revision']
            or framework.get('proposal') or framework.get('needs_coordination_review')):
        raise ValueError('Review and align the current framework before effort scope reconciliation.')
    if account['framework_revision'] > framework['revision']:
        raise ValueError('An effort account cannot adopt an older framework.')
    check_bindings(state, account['requirement_tokens'])
    current = scope.binding(state, row)
    prior = scope.record_binding(state, account, row)
    if current['goals'] != prior['goals']:
        raise ValueError('Changed selected goals need a dedicated assignment reassessment; do not silently rebind them.')
    job, spent = _spent(state, account)
    guard = {'account': account, 'latest_task': job, 'boundary': boundary(row),
             'framework': {k:framework.get(k) for k in ('revision','aligned_revision','content')},
             'scope_binding': current,
             'requirement_tokens': account['requirement_tokens']}
    return {'preview_token': token(canonical(guard)), 'account_id': account_id,
            'account_revision': account['revision'], 'latest_task_id': job['id'],
            'framework_revision': framework['revision'], 'scope_revision': row['scope_revision'],
            'scope_binding': current, 'previous_scope_binding': deepcopy(prior),
            'changes_required': prior != current,
            'consumed_seconds': spent, 'remaining_seconds': account['authorized_total_seconds'] - spent}


def apply(state, data, job, project):
    if job.get('outcome_key') or job.get('channel') != 'orchestrator':
        raise ValueError('Only the orchestrator may reassess retained effort scope.')
    view = preview(state, data.get('account_id'))
    if (type(data.get('expected_revision')) is not int or data['expected_revision'] != view['account_revision']
            or data.get('expected_preview_token') != view['preview_token']):
        raise ValueError('The account, settled return or accepted scope changed; read a fresh effort scope preview.')
    if not view['changes_required']:
        raise ValueError('This effort account already binds the current scope.')
    reason = text(data.get('reason'), 'Effort scope rationale', 4000)
    review = text(data.get('compatibility_review'), 'Compatibility of retained work with accepted scope and exclusions', 12000)
    evidence = pins(state, data.get('references', []), project)
    account = state['effort_accounts'][view['account_id']]
    before = {k: deepcopy(v) for k, v in account.items() if k != 'history'}
    account.setdefault('history', []).append(before)
    account.update(revision=account['revision'] + 1, framework_revision=view['framework_revision'],
                   scope_binding=deepcopy(view['scope_binding']))
    receipt = {'at': now(), 'by': job['id'], 'reason': reason, 'compatibility_review': review,
               'previous_account_revision': before['revision'], 'account_revision': account['revision'],
               'framework_revision': view['framework_revision'], 'latest_task_id': view['latest_task_id'],
               'consumed_seconds': view['consumed_seconds'], 'remaining_seconds': view['remaining_seconds'],
               'references': deepcopy(data['references']), 'evidence_pins': evidence,
               'funding_changed': False, 'dispatch_created': False, 'restrictions_changed': False}
    account.setdefault('scope_reconciliations', []).append(receipt)
    # Verify the actual continuation contract, rather than merely updating a revision label.
    effort.check_scope(state, account)
    event(state, 'orchestrator', 'Effort scope reconciled without funding or dispatch', reason)
    return deepcopy(receipt)


def review(state, result, job, project):
    actions = result.get('v3_effort_scope_reconciliations', [])
    if not isinstance(actions, list) or len(actions) > 16:
        raise ValueError('Use at most 16 effort scope reassessments.')
    seen = set()
    for data in actions:
        if data.get('account_id') in seen:
            raise ValueError('Reconcile an effort account only once in a response.')
        seen.add(data.get('account_id'))
        apply(state, data, job, project)
