"""Project a delivery plan from current outcomes, activity waits and authorized jobs."""
from copy import deepcopy
from datetime import date

from .contracts import identifier
from .workspace import text


def _date(value, label):
    if value is None:
        return None
    if isinstance(value, str):
        try:
            if date.fromisoformat(value).isoformat() == value:
                return value
        except ValueError:
            pass
    raise ValueError(f'{label} must use YYYY-MM-DD or be null.')


def validate(value, outcomes):
    required = {'milestone', 'acceptance', 'forecast_date', 'priorities', 'date_drivers'}
    optional = {'forecast_end_date', 'budget', 'owner_key', 'milestone_key'}
    if not isinstance(value, dict) or not required <= value.keys() <= required | optional:
        raise ValueError('A delivery plan needs the result, acceptance tests, forecast, priorities and date drivers.')
    acceptance, priorities, drivers = (value[k] for k in ('acceptance', 'priorities', 'date_drivers'))
    if not isinstance(acceptance, list) or not 1 <= len(acceptance) <= 8:
        raise ValueError('Use 1–8 observable acceptance tests for the next usable result.')
    if not isinstance(priorities, list) or len(priorities) > 32:
        raise ValueError('Rank at most 32 outcomes for the next usable result.')
    priorities = [identifier(k, 'Delivery priority outcome') for k in priorities]
    if len(set(priorities)) != len(priorities) or any(k not in outcomes for k in priorities):
        raise ValueError('Each priority must name a different established or proposed outcome.')
    if not isinstance(drivers, list) or len(drivers) > 8:
        raise ValueError('Name at most 8 activities or outcomes that govern the forecast.')
    normalized_drivers = []
    seen = set()
    fields = {'outcome_key', 'activity', 'reason', 'next_check_date'}
    for driver in drivers:
        if not isinstance(driver, dict) or not fields <= driver.keys() <= fields | {'need_by_date'}:
            raise ValueError('A date driver needs an outcome, exact activity or empty string, reason and next check date.')
        key = identifier(driver['outcome_key'], 'Date driver outcome')
        activity = '' if driver['activity'] == '' else identifier(driver['activity'], 'Date driver activity')
        if key not in outcomes or (key, activity) in seen:
            raise ValueError('Date drivers must name distinct activities or whole outcomes in established or proposed outcomes.')
        seen.add((key, activity))
        normalized_drivers.append({'outcome_key': key, 'activity': activity,
            'reason': text(driver['reason'], 'Why this sets the delivery date', 1500),
            'next_check_date': _date(driver['next_check_date'], 'Next check date'),
            'need_by_date': _date(driver.get('need_by_date'), 'Need-by date')})
    start = _date(value['forecast_date'], 'Forecast date')
    end = _date(value.get('forecast_end_date'), 'Forecast end date')
    if end and (not start or end < start):
        raise ValueError('The forecast end date must be on or after the forecast date.')
    budget = value.get('budget')
    owner = value.get('owner_key', '')
    if owner != '' and identifier(owner, 'Delivery owner outcome') not in outcomes:
        raise ValueError('The accountable delivery owner must name an established or proposed outcome.')
    milestone_key = value.get('milestone_key', '')
    if milestone_key != '':
        milestone_key = identifier(milestone_key, 'Delivery milestone key')
    return {'milestone': text(value['milestone'], 'Next usable result', 1500),
        'owner_key': owner, 'milestone_key': milestone_key,
        'acceptance': [text(test, 'Acceptance test', 1000) for test in acceptance],
        'forecast_date': start, 'forecast_end_date': end,
        'budget': '' if budget in (None, '') else text(budget, 'Delivery planning budget', 1000),
        'priorities': priorities, 'date_drivers': normalized_drivers}


def _assignment(delivery):
    return bool(delivery.get('outcome_key') and delivery.get('communication_version')
                and delivery.get('trigger') == 'outcome_followup')


def prioritize_deliveries(plan, deliveries):
    """Order saved owner assignments, keeping reviews, replies and returns in their slots."""
    ranks = {key: index for index, key in enumerate((plan.get('delivery') or {}).get('priorities', []))}
    if not ranks:
        return deliveries
    def candidate(item):
        return item['status'] == 'pending' and _assignment(item)
    ranked = iter(sorted((item for item in deliveries if candidate(item)),
                         key=lambda item: ranks.get(item['outcome_key'], len(ranks))))
    return [next(ranked) if candidate(item) else item for item in deliveries]


def _owner_jobs(state):
    from .communications import LIVE
    jobs = {}
    for item in state['jobs']:
        key = item.get('outcome_key')
        if key and item['status'] in LIVE:
            jobs.setdefault(key, []).append(item)
    return jobs


def _inputs(state, key, activity, row, activity_row=None):
    from .coordination import missing_inputs
    from .delegation import missing
    from .workshop_waits import _current_owner

    inputs = [{'kind': 'prerequisite', 'id': p['key'], 'title': p['title'], 'owner': p['owner'],
               'need': p['completion'], 'next_check': p['when'], 'request_id': p.get('decision_id')}
              for p in missing_inputs(state, key, activity or None)
              if not activity or p['key'] not in row.get('prerequisite_keys', [])]
    for dep in missing(state, key, activity or None):
        provider = state['outcomes'].get(dep['provider'], {})
        inputs.append({'kind': 'peer', 'id': dep['key'], 'title': dep['required_output'],
                       'owner': provider.get('title', dep['provider']), 'need': dep['acceptance']})
    if not activity:
        return inputs
    for request in state['decisions']:
        if (request['status'] == 'pending' and {'outcome_key': key, 'activity': activity} in request.get('applies_to', [])
                and not any(entry.get('request_id') == request['id'] for entry in inputs)):
            inputs.append({'kind': 'client', 'id': request['id'], 'title': request['headline'],
                'owner': 'Client', 'need': request['summary'], 'next_check': request.get('request_when'),
                'request_id': request['id']})
    workshop_waits = state.get('workshop_owner_waits', {}) if activity_row and activity_row['status'] == 'blocked' else {}
    for wait in workshop_waits.values():
        if (wait['outcome_key'] == key and wait['activity'] == activity
                and wait['status'] in {'pending', 'received'} and _current_owner(state, wait, row)):
            inputs.append({'kind': 'workshop', 'id': wait['request_id'],
                'title': 'Workshop reply' if wait['status'] == 'pending' else 'Workshop reply ready for owner assessment',
                'owner': 'Workshop', 'need': (activity_row or {}).get('waiting_for')})
    return inputs


def snapshot(state, *, include_metrics=True):
    """Report actual gating separately from saved planning dates and authorization."""
    from .outcomes import can_run
    from .ownership import runnable
    from .runtime_wait import reason, waiting
    from .v3_policy import available_effort

    plan = state.get('coordination_plan') or {}
    delivery = deepcopy(plan.get('delivery'))
    outcomes = state.get('outcomes', {})
    jobs = _owner_jobs(state)
    pending = {}
    for item in state.get('outcome_outbox', []):
        if item['status'] == 'pending' and item.get('outcome_key'):
            pending.setdefault(item['outcome_key'], item)

    control = state.get('project_control', {}).get('last_action')
    hold = {'pause': 'Project paused', 'stop': 'Project stopped'}.get(control)
    if not hold and available_effort(state) <= 0:
        hold = 'Client effort or stop-time boundary reached'
    priorities = (delivery or {}).get('priorities', [])
    drivers = {(d['outcome_key'], d['activity']): d for d in (delivery or {}).get('date_drivers', [])}
    rows = []
    for key in dict.fromkeys([*priorities, *outcomes]):
        row = outcomes.get(key)
        if not row:
            continue
        live = jobs.get(key, [])
        current = next((job for job in live if job['status'] in {'running', 'stopping'}), live[0] if live else {})
        assigned = pending.get(key, {})
        available = {activity['key'] for activity in runnable(row, state)}
        outcome_inputs = _inputs(state, key, '', row)
        try:
            can_run(state, row)
            unavailable = ''
        except ValueError as exc:
            unavailable = str(exc)
        waiting_session = reason(current) if waiting(current) else ''
        activities = []
        workflow = row.get('workflow', {}).get('activities', [])
        activity_titles = {item['key']: item['title'] for item in workflow}
        completed = {item['key'] for item in workflow if item['status'] == 'complete'}
        for item in workflow:
            activity = item['key']
            inputs = _inputs(state, key, activity, row, item) if item['status'] != 'complete' else []
            predecessors = [activity_titles.get(dep, dep) for dep in item['depends_on'] if dep not in completed]
            status = item['status']
            runnable_now = activity in available and not unavailable and row['status'] not in {'deferred', 'complete', 'review'}
            if status in {'ready', 'active'} and not runnable_now:
                status = 'waiting'
            activities.append({'key': activity, 'title': item['title'], 'status': status,
                'runnable': runnable_now, 'reason': item['waiting_for'], 'predecessors': predecessors, 'inputs': inputs,
                'next_check_date': drivers.get((key, activity), {}).get('next_check_date')})
        runnable_work = any(a['runnable'] for a in activities)
        if not workflow and row['status'] in {'ready', 'active'}:
            runnable_work = not unavailable
        status = current.get('status') or ('dispatch_pending' if assigned else row['status'])
        if not current and not assigned and runnable_work and hold:
            status = 'held'
        elif not current and not assigned and runnable_work:
            status = 'ready'
        elif not current and not assigned and status in {'ready', 'active'}:
            status = 'waiting'
        rows.append({'key': key, 'title': row['title'], 'status': status,
            'priority': priorities.index(key) + 1 if key in priorities else None,
            'runnable': runnable_work, 'owner': current.get('owner_label') or row.get('owner'),
            'reason': current.get('error') or waiting_session or assigned.get('error') or unavailable or
                      (hold if status == 'held' else ''), 'next_step': row.get('next_step'),
            'inputs': outcome_inputs, 'activities': activities,
            'next_check_date': drivers.get((key, ''), {}).get('next_check_date')})
    result = {'plan': delivery, 'rows': rows, 'hold': hold}
    if delivery and include_metrics:
        from .delivery_metrics import project_delivery_metrics
        result['metrics'] = project_delivery_metrics(state)
    return result
