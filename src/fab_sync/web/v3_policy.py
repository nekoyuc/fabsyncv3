"""Client authority, causal admission, and explicitly incomplete resource accounting.

All mutation functions run inside Workspace's existing SQLite transaction. Guide
records are deliberately excluded from execution inputs and resource hard bounds.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math

from .workspace import identifier, now, text

from .contracts import CLIENT_AREAS
LIVE = {'queued', 'running', 'stopping', 'held'}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def initialize(state):
    state.update(app_version=3, execution_contract_version=3)
    state.setdefault('authority', {'revision': 1, 'source': 'client',
        'client_areas': sorted(CLIENT_AREAS),
        'delegation': 'The team chooses execution plans, methods, local corrections, coordination and internal effort allocations toward agreed goals.',
        'hard_effort_seconds': None, 'stop_at': None, 'external_commitments': [], 'history': []})
    for field in ('v3_events', 'result_packages', 'result_feedback', 'feedback_submissions'):
        state.setdefault(field, {})


def save_authority(state, data):
    """Only the authenticated client API calls this function; never model output."""
    if state.get('is_example'):raise ValueError('This example is read-only. Set delegation on an actual project.')
    initialize(state)
    authority = state['authority']
    if data.get('expected_revision') != authority['revision']:
        raise ValueError('Client delegation changed. Reload before editing it.')
    if set(data) - {'expected_revision', 'hard_effort_seconds', 'stop_at', 'external_commitments'}:
        raise ValueError('Unknown client authority field.')
    bound = data.get('hard_effort_seconds')
    if bound is not None and (type(bound) is not int or bound <= 0):
        raise ValueError('A client effort bound must be a positive number of cumulative agent-session seconds, or null.')
    stop_at = data.get('stop_at') or None
    if stop_at:
        dt = datetime.fromisoformat(stop_at.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            raise ValueError('A client stop time needs an explicit time zone.')
        stop_at = dt.astimezone(timezone.utc).isoformat()
    commitments = data.get('external_commitments', [])
    if not isinstance(commitments, list) or len(commitments) > 20:
        raise ValueError('Provide at most 20 explicit delegated commitments.')
    commitments = [text(v, 'Delegated commitment', 2000) for v in commitments]
    authority['history'].append({k: deepcopy(v) for k, v in authority.items() if k != 'history'})
    authority.update(revision=authority['revision'] + 1, hard_effort_seconds=bound,
        stop_at=stop_at, external_commitments=commitments, updated_at=now())
    return deepcopy(authority)


def elapsed(job, at=None):
    if not job.get('started_at'):
        return 0.0
    end = job.get('finished_at') or at or now()
    return max(0.0, (datetime.fromisoformat(end) - datetime.fromisoformat(job['started_at'])).total_seconds())


def resources(state):
    """Never translate elapsed time into money or count children twice."""
    at = now()
    owners = {}
    known_tokens = 0
    covered = 0
    children = []
    jobs = state.get('jobs', [])
    for j in jobs:
        key = j.get('outcome_key') or 'orchestrator'
        o = owners.setdefault(key, {'owner': j.get('owner_label') or key, 'elapsed_seconds': 0,
            'sessions': 0, 'tokens': 0, 'token_sessions': 0})
        o['elapsed_seconds'] += elapsed(j, at)
        o['sessions'] += 1
        usages=list(j.get('turn_usage',{}).values()) or [j.get('usage',{})]
        # last is per turn. total is a resumed-thread cumulative counter.
        values=[(u.get('last') or {}).get('totalTokens') for u in usages]
        known=[v for v in values if type(v) is int and v>=0]
        tokens=sum(known)
        if known:
            known_tokens += tokens
            covered += 1
            o['tokens'] += tokens
            o['token_sessions'] += 1
        raw_children = j.get('subagents', [])
        if isinstance(raw_children, dict):
            raw_children = list(raw_children.values())
        for child in raw_children:
            children.append({'parent_task_id': j['id'], 'owner': key,
                'id': child.get('id') or child.get('thread_id') or child.get('agent_path'),
                'status': child.get('status'), 'usage': None, 'cost_usd': None,
                'coverage': 'observed; individual usage unavailable'})
    return {'as_of': at, 'elapsed_session_seconds': sum(o['elapsed_seconds'] for o in owners.values()),
        'elapsed_definition': 'Sum of top-level execution session elapsed time, including concurrent sessions. Children overlap parents; elapsed time is not billed cost or human labor.',
        'owners': owners, 'children': children, 'observed_child_count': len(children),
        'known_turn_tokens': known_tokens if covered else None,
        'token_coverage': {'sessions_with_turn_usage': covered, 'sessions_total': len(jobs),
            'children': 'unknown', 'complete': covered == len(jobs) and not children and bool(jobs)},
        'cost_usd': None, 'cost_coverage': 'unknown; no billing or price attribution is available',
        'guide': {'sessions': len(state.get('guide_jobs', [])), 'separate_from_execution': True,
            'elapsed_seconds': sum(elapsed(j, at) for j in state.get('guide_jobs', []))}}


def available_effort(state, *, exclude_task_id=None):
    """Reserve every concurrent running turn against a client-supplied bound."""
    a = state.get('authority', {})
    remaining = math.inf
    if a.get('hard_effort_seconds') is not None:
        used = 0
        for j in state.get('jobs', []):
            if j['id'] == exclude_task_id:
                continue
            if j['status'] in {'running', 'stopping'} or (j['status']=='queued' and j.get('v3_reserved_seconds')):
                used += max(elapsed(j), j.get('v3_reserved_seconds', j.get('task_time_limit', 0)))
            else:
                used += elapsed(j)
        remaining = a['hard_effort_seconds'] - used
    if a.get('stop_at'):
        remaining = min(remaining, (datetime.fromisoformat(a['stop_at']) - datetime.now(timezone.utc)).total_seconds())
    return max(0.0, remaining)


def admission(state, *, cause, recipient, payload):
    """One receipt per causal input and recipient; conflicting reuse is rejected."""
    initialize(state)
    key = digest([cause, recipient])
    signature = digest(payload)
    old = state['v3_events'].get(key)
    if old:
        if old['signature'] != signature:
            raise ValueError('A causal event ID was reused with a different payload.')
        old['duplicate_count'] += 1
        return old, False
    row = {'id': key, 'cause': cause, 'recipient': recipient, 'signature': signature,
        'status': 'admitted', 'at': now(), 'duplicate_count': 0}
    state['v3_events'][key] = row
    return row, True


def admit_job(state, job):
    from .coordination_inputs import enqueue
    initialize(state)
    job.update(v3=True, slug=state['slug'], execution_contract_version=3)
    cause = job.get('delivery_id') or job.get('intake_submission_id') or job['id']
    recipient = job.get('outcome_key') or 'orchestrator'
    receipt, fresh = admission(state, cause=cause, recipient=recipient,
        payload={'prompt': job['prompt'], 'scope': job.get('outcome_scope_revision'),
            'trigger': job['trigger']})
    if not fresh and receipt.get('task_id'):
        return next(j for j in state['jobs'] if j['id'] == receipt['task_id'])
    result = enqueue(state, job)
    receipt.update(task_id=result['id'], status='queued' if result['status'] == 'queued' else 'held')
    result.setdefault('causal_event_ids', []).append(receipt['id'])
    return result


def continuation_gate(state, outcome_key, parent, identity, prompt, trigger):
    """Repeated unchanged progress gets one economic judgment, never an idle loop."""
    if trigger != 'local_continuation' or not outcome_key:
        return outcome_key, identity, prompt, trigger
    from pathlib import Path
    from .completion import bounded_contribution
    from .communications import reference_versions
    from .requirement_amendments import bindings
    row = state['outcomes'][outcome_key]
    job = next(j for j in state['jobs'] if j['id'] == parent)
    project = Path(job['writable_directory']).parents[2]
    bounded = bounded_contribution(job)
    result = job['completion_result'] if bounded else row
    refs = result.get('references', [])
    signature = digest({'scope': row['scope_revision'], 'requirements': bindings(state, row),
        'progress': {k: result.get(k) for k in ('exists', 'changed', 'uncertainties', 'goal_attainment')},
        'activities': row.get('workflow', {}).get('activities', []),
        'evidence': reference_versions(state, refs, project)})
    if bounded:
        predecessor = next((j for j in state['jobs'] if j['id'] == job.get('continuation_of')), {})
        previous_signature = predecessor.get('contribution_progress_signature')
        job['contribution_progress_signature'] = signature
    else:
        continuations = state.setdefault('v3_continuations', {})
        previous_signature = continuations.get(outcome_key, {}).get('signature')
        continuations[outcome_key] = {'signature': signature, 'task_id': parent, 'at': now()}
    if previous_signature == signature:
        return None, 'stalled:'+outcome_key+':'+signature, (
            'The owner '+outcome_key+' returned unchanged progress and evidence twice. '
            'Inspect the saved work and choose a different useful approach, a precise dependency wait, or a deferral. '
            'Do not repeat the same continuation or ask the client to approve an execution plan or internal funding.'), 'stalled_owner'
    return outcome_key, identity, prompt, trigger


def settle_events(state):
    jobs = {j['id']: j for j in state.get('jobs', [])}
    for e in state.get('v3_events', {}).values():
        j = jobs.get(e.get('task_id'))
        if j:
            e['status'] = j['status']


def enrich(state):
    initialize(state)
    settle_events(state)
    state['v3_resources'] = resources(state)
    state['v3_stage'] = 1
    state['v3_supported_work'] = 'Digital research, design and inspectable proposals, plus workshop requests. The workshop operator executes or rejects physical requests without another approval stage.'
