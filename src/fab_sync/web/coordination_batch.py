"""Share a coordinator turn across reports of the same kind of project gap."""
from datetime import datetime

from .workspace import now


TRIGGERS = {'communication_repair', 'coordination_recovery'}
SEPARATE = ('review_for', 'review_context', 'checkpoint_repair', 'context_failure_ids',
            'context_recovery_binding', 'resumes_job_id', 'saved_report_job_id', 'restart_held',
            'framework_deferred', 'execution_unsettled', 'runtime_wait', 'reconcile_outcome_keys',
            'effort_limit_seconds', 'turn_limit_seconds', 'client_bound_reached')
UNASSESSED = {'pending', 'needs_attention'}
MAX_INPUTS = 32


def _input(state, jobs, task, *, delivery=False):
    trigger = task.get('trigger')
    if trigger not in TRIGGERS or task.get('outcome_key') or any(task.get(k) for k in SEPARATE):
        return None
    if not delivery and (task.get('channel') != 'orchestrator' or task.get('started_at') or task.get('turn_started_at')):
        return None
    source = jobs.get(task.get('parent'), {})
    if (source.get('channel') != 'orchestrator' or source.get('status') != 'complete'
            or source.get('execution_unsettled')):
        return None
    identity = task.get('id' if delivery else 'delivery_id')
    alert_id = 'gap:' + source['id']
    alert = state.get('communication_alerts', {}).get(alert_id)
    if trigger == 'coordination_recovery':
        if not alert or alert.get('recovery_delivery_id') != identity or alert.get('interrupted'):
            return None
    elif identity != 'communication-repair-' + source['id']:
        return None
    row = {'source_task_id': source['id'], 'delivery_id': identity, 'trigger': trigger}
    if alert:
        row['alert_id'] = alert_id
    if not delivery:
        row['job_id'] = task['id']
    return row


def _inputs(state, jobs, job):
    row = _input(state, jobs, job)
    return (job.get('coordination_inputs') or [row]) if row else []


def _binding(job):
    return job.get('framework_revision'), job.get('model', ''), job.get('model_reason', '')


def _prompt(inputs):
    return (
        'Resolve these saved project coordination gaps together in one pass. Inspect the exact source task '
        'reports and their saved actions. Use the current project view to find worthwhile independent work '
        'and assign it, or record the actual project disposition with its wake-up route. Decide what each '
        'source still needs, preserve exact checkpoints and authority, and avoid repeating completed work. '
        'Only linked owner returns are part of this batch.\n\n'
        + '\n'.join(f"- Source task {row['source_task_id']} · {row['trigger']} · {row['delivery_id']}" for row in inputs))


def _merge(state, carrier, inputs, donors):
    carrier['coordination_inputs'] = list({row['delivery_id']: row for row in inputs}.values())
    for donor in donors:
        donor.update(status='cancelled', coalesced_into=carrier['id'], finished_at=now(),
                     coordination_resolution='Included in the saved coordination batch.')
    outbox = {row['id']: row for row in state.get('outcome_outbox', [])}
    for row in carrier['coordination_inputs']:
        delivery = outbox.get(row['delivery_id'])
        if not delivery or row.get('job_id') == carrier['id']:
            continue
        delivery['coalesced_into'] = carrier['id']
        if delivery['status'] == 'pending':
            delivery.update(status='delivered', job_id=row.get('job_id', carrier['id']), error='')
        if 'job_id' not in row:
            carrier['delivery_ids'] = list(dict.fromkeys([*carrier.get('delivery_ids', []), delivery['id']]))


def compact(state, status, *, exclude=()):
    """Group unstarted saved jobs without releasing a pause or changing live inputs."""
    if status not in {'queued', 'held'}:
        return []
    jobs = {j['id']: j for j in state['jobs']}
    groups = {}
    for job in jobs.values():
        if job['status'] == status and job['id'] not in exclude:
            inputs = _inputs(state, jobs, job)
            if inputs:
                groups.setdefault(_binding(job), []).append((job, inputs))
    merged = []
    for group in groups.values():
        if len(group) < 2:
            continue
        carrier, inputs = group[0]
        inputs = list(inputs)
        donors = []
        for other, extra in group[1:]:
            if len(inputs) + len(extra) > MAX_INPUTS:
                if donors:
                    _merge(state, carrier, inputs, donors)
                    merged.extend(j['id'] for j in donors)
                carrier, inputs, donors = other, list(extra), []
            else:
                donors.append(other)
                inputs.extend(extra)
        if donors:
            _merge(state, carrier, inputs, donors)
            merged.extend(j['id'] for j in donors)
    return merged


def compact_held(state):
    return compact(state, 'held')


def _returns(state, jobs, outbox, row):
    delivery = outbox.get(row['delivery_id'], {})
    job = jobs.get(row.get('job_id'), {})
    linked = {row['delivery_id']}
    source = jobs[row['source_task_id']]
    if source.get('trigger') == 'communication_repair' and source.get('delivery_id'):
        linked.add(source['delivery_id'])
    explicit = set(delivery.get('return_message_ids', [])) | set(job.get('return_message_ids', []))
    return [m['id'] for m in state.get('owner_returns', {}).values() if m['status'] in UNASSESSED
            and (m.get('review_delivery_id') in linked or m['id'] in explicit and not m.get('review_delivery_id'))]


def _after(value, reference):
    return bool(value and reference and datetime.fromisoformat(value) > datetime.fromisoformat(reference))


def _current_disposition(state):
    from .communications import validate_disposition
    from .requirement_amendments import token

    disposition = state.get('coordination_disposition', {})
    if (not disposition.get('at') or not disposition.get('job_id')
            or disposition.get('framework_revision') != state['framework']['revision']
            or disposition.get('requirement_tokens') != {r['id']: token(r) for r in state['requirements']}):
        return {}
    fields = {k: v for k, v in disposition.items() if k not in {'job_id', 'at', 'framework_revision', 'requirement_tokens'}}
    try:
        validate_disposition(state, fields, {}, enforce_work_rules=True)
    except ValueError:
        return {}
    return disposition


def _current_owner_assignments(state, jobs):
    from .requirement_amendments import bindings
    from .scope import binding

    revision = state['framework']['revision']
    for job in jobs.values():
        parent = jobs.get(job.get('parent'), {})
        outcome = state.get('outcomes', {}).get(job.get('outcome_key'))
        if (not outcome or job.get('trigger') != 'outcome_followup' or job['status'] not in {'queued', 'running'}
                or job.get('execution_unsettled') or job.get('framework_deferred') or job.get('runtime_wait')
                or job.get('framework_revision') != revision or job.get('outcome_scope_revision') != outcome['scope_revision']
                or parent.get('channel') != 'orchestrator' or parent['status'] != 'complete'):
            continue
        if (job.get('requirement_tokens') == bindings(state, outcome)
                and job.get('scope_binding') == binding(state, outcome)):
            yield job


def _settle(state, row, by, resolution):
    row.update(status='settled', resolved_by=by, resolution=resolution)
    notice = state.get('communication_alerts', {}).get(row.get('alert_id'))
    if notice and notice['status'] == 'open':
        notice.update(status='resolved', resolved_at=now(), resolved_by=by,
                      resolution=resolution, recovery_state='resolved')


def prepare(state, carrier):
    """Claim the compatible jobs and due deliveries at dispatch, then recheck their evidence."""
    jobs = {j['id']: j for j in state['jobs']}
    inputs = list(_inputs(state, jobs, carrier))
    if not inputs:
        return []
    donors = []
    for job in jobs.values():
        if job['id'] == carrier['id'] or job['status'] != 'queued' or _binding(job) != _binding(carrier):
            continue
        extra = _inputs(state, jobs, job)
        if extra and len(inputs) + len(extra) <= MAX_INPUTS:
            donors.append(job)
            inputs.extend(extra)
    outbox = {d['id']: d for d in state.get('outcome_outbox', [])}
    represented = {j.get('delivery_id') for j in jobs.values()}
    for delivery in outbox.values():
        if len(inputs) >= MAX_INPUTS:
            break
        if (delivery['status'] != 'pending' or delivery['id'] in represented
                or _binding({**delivery, 'framework_revision': state['framework']['revision']}) != _binding(carrier)
                or _after(delivery.get('retry_at'), now())):
            continue
        row = _input(state, jobs, delivery, delivery=True)
        if row:
            inputs.append(row)
    _merge(state, carrier, inputs, donors)

    disposition = _current_disposition(state)
    assignments = list(_current_owner_assignments(state, jobs))
    active, return_ids = [], []
    for row in carrier['coordination_inputs']:
        linked = _returns(state, jobs, outbox, row)
        notice = state.get('communication_alerts', {}).get(row.get('alert_id'), {})
        source = jobs[row['source_task_id']]
        assignment = next((j for j in assignments if _after(j.get('created_at'), source.get('finished_at'))), None)
        if not linked and notice.get('status') == 'resolved':
            _settle(state, row, notice.get('resolved_by'), 'The exact coordination alert was resolved.')
        elif not linked and _after(disposition.get('at'), notice.get('at') or source.get('finished_at')):
            _settle(state, row, disposition['job_id'], 'A newer validated project disposition owns the next action.')
        elif not linked and assignment:
            _settle(state, row, assignment['parent'], 'The current owner assignment '+assignment['id']+' owns the next action.')
        else:
            active.append(row)
            return_ids.extend(linked)
    carrier['coordination_return_ids'] = list(dict.fromkeys(return_ids))
    if active:
        carrier['prompt'] = _prompt(active)
    else:
        carrier.update(status='cancelled', finished_at=now(),
                       coordination_resolution='All saved coordination gaps were already settled before dispatch.')
    return [j['id'] for j in donors]


def finish(state, job, *, gap):
    for row in job['coordination_inputs']:
        if row.get('status') == 'settled':
            continue
        if gap:
            row['status'] = 'needs_attention'
            notice = state.get('communication_alerts', {}).get(row.get('alert_id'))
            if notice and notice['status'] == 'open':
                notice['recovery_state'] = 'blocked'
        else:
            _settle(state, row, job['id'], 'The combined coordination turn recorded the next action.')
