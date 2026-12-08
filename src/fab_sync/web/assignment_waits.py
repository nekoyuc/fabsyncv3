"""Bind an explicit owner-return wait to the exact saved assignment."""
from copy import deepcopy


def bind_submitted_owner_waits(state, disposition, job_id):
    if not isinstance(disposition, dict):
        return disposition
    waits = deepcopy(disposition.get('wait_for'))
    if not isinstance(waits, list):
        return disposition
    for wait in waits:
        if not isinstance(wait, dict) or wait.get('kind') != 'owner_return':
            continue
        identity = wait.get('id')
        if not isinstance(identity, str) or not identity.startswith('submitted:'):
            continue
        outcome = identity.removeprefix('submitted:')
        matches = [delivery for delivery in state.get('outcome_outbox', [])
                   if delivery.get('parent') == job_id and delivery.get('outcome_key') == outcome
                   and delivery.get('trigger') == 'outcome_followup' and delivery.get('status') == 'pending']
        if len(matches) != 1:
            raise ValueError('Link an owner return to exactly one assignment in this report with submitted:<outcome-key>.')
        wait['id'] = matches[0]['id']
    return {**disposition, 'wait_for': waits}


def matches_return(state, job, identity):
    """Match an assignment's job or delivery through its local continuation chain."""
    seen = set()
    while job.get('outcome_key') and job.get('id') not in seen:
        if identity in (job['id'], job.get('delivery_id')):
            return True
        seen.add(job['id'])
        predecessor = job.get('continuation_of') if job.get('trigger') == 'local_continuation' else None
        if not predecessor:
            return False
        outcome = job['outcome_key']
        job = next((prior for prior in reversed(state['jobs']) if prior['id'] == predecessor
                    and prior.get('outcome_key') == outcome), {})
    return False


def active_return(state, identity):
    for job in state['jobs']:
        if job.get('status') in {'queued', 'running', 'held', 'stopping'} and matches_return(state, job, identity):
            return True
    for delivery in state.get('outcome_outbox', []):
        if delivery.get('status') != 'pending' or not delivery.get('outcome_key'):
            continue
        if delivery['id'] == identity:
            return True
        if delivery.get('trigger') == 'local_continuation' and delivery.get('continuation_of'):
            predecessor = next((job for job in reversed(state['jobs']) if job['id'] == delivery['continuation_of']), {})
            if predecessor.get('outcome_key') == delivery['outcome_key'] and matches_return(state, predecessor, identity):
                return True
    return False
