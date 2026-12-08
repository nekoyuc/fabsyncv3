"""Wake an already-assigned owner without creating an assignment or allowance."""
from .completion import bounded_contribution
from .communications import LIVE
from .workspace import now


def owner_wake_status(state, outcome_key, *, expected_parent=None, ignore_delivery_id=None):
    """Return the settled grant that can be carried, or a temporary/permanent status."""
    if (state.get('project_control', {}).get('last_action') in {'pause', 'stop'}
            or state.get('communication_control', {}).get('resume_required')):
        return None, 'waiting'
    if state.get('is_example'):
        return None, 'unavailable'
    jobs = [j for j in state['jobs'] if j.get('outcome_key') == outcome_key]
    if (any(j['status'] in LIVE or j.get('execution_unsettled') for j in jobs)
            or any(j['status'] == 'stopping' for j in state['jobs'])
            or any(d.get('outcome_key') == outcome_key and d.get('status') == 'pending'
                   and d['id'] != ignore_delivery_id for d in state.get('outcome_outbox', []))):
        return None, 'waiting'
    row = state.get('outcomes', {}).get(outcome_key)
    if not row or row.get('goal_attainment') == 'achieved' or row.get('status') in {'complete', 'review'}:
        return None, 'unavailable'
    prior = next((job for job in reversed(jobs) if not bounded_contribution(job)), None)
    if (not prior or prior['status'] != 'complete' or not prior.get('started_at')
            or not prior.get('finished_at') or not prior.get('effort_limit_seconds')
            or prior.get('restricted_stage') or prior.get('effort_review_delivery_id')
            or prior.get('outcome_scope_revision') != row['scope_revision']
            or expected_parent is not None and prior['id'] != expected_parent):
        return None, 'unavailable'
    from . import effort, outcomes, scope
    from .ownership import boundary
    from .requirement_amendments import bindings
    if prior.get('assigned_boundary') != boundary(row) or prior.get('requirement_tokens') != bindings(state, row):
        return None, 'unavailable'
    account = state.get('effort_accounts', {}).get(prior.get('effort_account_id'))
    if prior.get('effort_account_id') and not account:
        return None, 'unavailable'
    try:
        outcomes.can_run(state, row)
        scope.check(state, prior, row)
        if account:
            effort.check_scope(state, account)
        consumed = effort.elapsed(prior)
    except (ValueError, KeyError):
        return None, 'unavailable'
    remaining = (account['authorized_total_seconds'] if account else prior['effort_limit_seconds'])
    if (remaining <= prior.get('budget_used', 0) + consumed
            or 'turn_limit_seconds' in prior
            and prior['turn_limit_seconds'] <= prior.get('turn_used_seconds', 0) + consumed):
        return None, 'unavailable'
    return prior, 'ready'


def stage_owner_wake(state, outcome_key, *, trigger, identity, prompt, expected_parent=None,
                     attachments=None, data=None):
    """Use the existing scheduler and turn/account inheritance for a named incoming event."""
    prior, status = owner_wake_status(state, outcome_key, expected_parent=expected_parent)
    if status != 'ready':
        return None
    from .outcomes import stage
    row = stage(state, prompt, outcome_key=outcome_key, model=prior.get('model', ''),
        model_reason=prior.get('model_reason', ''), parent=prior['id'], trigger=trigger, identity=identity,
        on_completion=prior.get('on_completion'), expected_scope_revision=prior['outcome_scope_revision'])
    row.update(continuation_of=prior['id'], communication_version=1)
    if attachments:
        row['intake_attachments'] = attachments
    if data:
        row.update(data)
    return row
