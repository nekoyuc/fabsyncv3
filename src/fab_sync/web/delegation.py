"""Versioned portfolio decisions and narrow, evidence-backed delivery dependencies.

This records orchestration judgment; it never invents assignments or authority.
Legacy projects acquire a plan only through an explicit current-context review.
"""
from copy import deepcopy
from datetime import datetime

from .workspace import now, text

LIVE = {'running', 'queued', 'held', 'stopping'}


def plan(state):
    return state.get('delegation_plan', {'revision': 0, 'capabilities': {}, 'dependencies': {}, 'decisions': {}})


def current(state, dependency, project=None):
    from .requirement_amendments import bindings
    bound = all(state.get('outcomes', {}).get(k, {}).get('scope_revision') == v
               for k, v in dependency['scope_revisions'].items()) and all(
        bindings(state, state['outcomes'][k]) == v for k, v in dependency['requirement_bindings'].items())
    accepted=dependency.get('acceptance_result')
    root=project or state.get('path')
    if bound and dependency['status'] == 'satisfied' and accepted and root:
        from pathlib import Path
        from .communications import reference_versions
        try:return reference_versions(state,accepted['references'],Path(root))==accepted['reference_versions']
        except (OSError,ValueError):return False
    return bound


def refresh_inputs(state,project):
    """Recheck accepted bytes at execution boundaries; preserve earlier evidence."""
    for d in plan(state)['dependencies'].values():
        if d['status']=='satisfied' and not current(state,d,project):
            d.setdefault('acceptance_history',[]).append(deepcopy(d['acceptance_result']))
            d.update(status='open',invalidated_at=now(),invalidation_reason='Accepted scope, requirements or evidence changed.')


def missing(state, outcome_key, activity=None):
    """An empty activity means an outcome gate; an activity gate stays local."""
    return [d for d in plan(state)['dependencies'].values()
            if d['consumer'] == outcome_key and d['activity'] == (activity or '')
            and d['status'] != 'superseded'
            and (d['status'] != 'satisfied' or not current(state, d))]


def ready(state):
    from .outcomes import can_run
    result = []
    for key, row in state.get('outcomes', {}).items():
        if row['status'] not in {'ready', 'active'} or row.get('goal_attainment') == 'achieved':
            continue
        if any(j.get('outcome_key') == key and j['status'] in LIVE for j in state['jobs']):
            continue
        if any(d.get('outcome_key') == key and d['status'] == 'pending' for d in state.get('outcome_outbox', [])):
            continue
        try:
            can_run(state, row)
        except ValueError:
            continue
        result.append(key)
    return result


def unreviewed_ready(state):
    """Do not make unchanged priority decisions into a repeated planning form."""
    from .requirement_amendments import bindings
    p=plan(state);result=[]
    for identity in ready(state):
        row=state['outcomes'][identity];choice=p['decisions'].get(identity)
        inputs={k:[d['status'],d.get('accepted_at'),d.get('superseded_by')]
                for k,d in p['dependencies'].items() if d['consumer']==identity}
        if (not choice or choice.get('scope_revision')!=row['scope_revision']
            or choice.get('requirement_bindings')!=bindings(state,row)
            or (choice.get('scope_binding') is not None and choice['scope_binding']!=__import__('fab_sync.web.scope',fromlist=['binding']).binding(state,row))
            or choice.get('input_states')!=inputs):
            result.append(identity)
    return result


def apply(state, result, job, project):
    """Validate and save one deliberate portfolio review, before staging any jobs."""
    review = result.get('delegation_review')
    if job.get('outcome_key'):
        if review is not None:
            raise ValueError('The orchestrator owns the delegation portfolio; owners choose their local workflow.')
        return
    # Absent fields are historical/third-party responses. Native v2 schemas carry
    # this field explicitly and must account for current ready work when assigning.
    if review is None:
        if 'delegation_review' in result and (result.get('assignments') or unreviewed_ready(state)):
            raise ValueError('Review delegation scale and ready independent work before issuing assignments.')
        return
    from .outcomes import get, key
    from .requirement_amendments import bindings
    from .reviews import validate_references
    previous = plan(state)
    if review.get('expected_revision') != previous['revision']:
        raise ValueError('The delegation plan changed; review the current portfolio.')
    clean = deepcopy(previous)
    for field in ('rationale', 'quality', 'cost', 'elapsed_time'):
        clean[field] = text(review.get(field), 'Delegation '+field, 4000)
    capabilities = review.get('capabilities', [])
    if not isinstance(capabilities, list) or len(capabilities) > 32:
        raise ValueError('Use at most 32 shared capabilities.')
    seen = set()
    for item in capabilities:
        identity = key(item.get('key'))
        if identity in seen:
            raise ValueError('Duplicate shared capability.')
        seen.add(identity)
        provider = get(state, item.get('provider'))
        consumers = item.get('consumers')
        if not isinstance(consumers, list) or not consumers or len(consumers) > 32 or len(set(consumers)) != len(consumers):
            raise ValueError('Name distinct consumers for a shared capability.')
        for consumer in consumers:
            get(state, consumer)
        if provider['key'] in consumers:
            raise ValueError('A shared capability needs a separate consumer.')
        existing = clean['capabilities'].get(identity)
        if existing and existing['provider'] != provider['key']:
            raise ValueError('Shared capability ownership is stable; explicitly reconcile it before replacement.')
        refs = item.get('references', [])
        validate_references(refs)
        clean['capabilities'][identity] = {'key': identity, 'provider': provider['key'], 'consumers': consumers,
            'contract': text(item.get('contract'), 'Shared capability output/interface', 4000), 'references': deepcopy(refs)}
    dependencies = review.get('dependencies', [])
    if not isinstance(dependencies, list) or len(dependencies) > 64:
        raise ValueError('Use at most 64 precise dependencies.')
    seen = set()
    for item in dependencies:
        identity = key(item.get('key'))
        if identity in seen:
            raise ValueError('Duplicate dependency.')
        seen.add(identity)
        provider, consumer = get(state, item.get('provider')), get(state, item.get('consumer'))
        if provider['key'] == consumer['key']:
            raise ValueError('Use the owner workflow for internal dependencies.')
        stage = item.get('stage')
        if stage not in {'interface', 'implementation', 'validation'}:
            raise ValueError('Specify whether an interface, implementation or validation result is needed.')
        activity = item.get('activity', '')
        if activity:
            from .contracts import identifier
            identifier(activity,'Dependency '+identity+' activity')
            # Activities may be declared before the owner chooses its workflow.
            # Until that named activity exists, only this named activity is gated.
        refs = item.get('references', [])
        validate_references(refs)
        body = {'key': identity, 'provider': provider['key'], 'consumer': consumer['key'], 'activity': activity,
                'stage': stage, 'required_output': text(item.get('required_output'), 'Required output', 4000),
                'acceptance': text(item.get('acceptance'), 'Dependency acceptance condition', 4000),
                'scope_revisions': {r['key']: r['scope_revision'] for r in (provider, consumer)},
                'requirement_bindings': {r['key']: bindings(state, r) for r in (provider, consumer)},
                'references': deepcopy(refs), 'status': 'open', 'created_at': now()}
        old = clean['dependencies'].get(identity)
        if old:
            fields = ('provider', 'consumer', 'activity', 'stage', 'required_output', 'acceptance', 'scope_revisions', 'requirement_bindings')
            if all(old[k] == body[k] for k in fields):
                body = old
            elif old['status'] == 'satisfied':
                raise ValueError('An accepted dependency contract is immutable; use a new dependency identity for changed scope.')
        clean['dependencies'][identity] = body
        predecessor=item.get('supersedes','')
        if predecessor:
            old=clean['dependencies'].get(predecessor)
            if not old or predecessor==identity or old['consumer']!=consumer['key']:
                raise ValueError('Supersede an exact earlier dependency for the same consumer.')
            if old.get('superseded_by') not in {None,identity}:
                raise ValueError('That dependency already has a different successor.')
            old.update(status='superseded',superseded_by=identity)
    # Outcome-wide cycles deadlock delivery; activity edges may represent a
    # legitimate exchange of interfaces, with independently runnable activities.
    graph = {}
    for d in clean['dependencies'].values():
        if not d['activity'] and d['status']!='superseded' and (d['status'] != 'satisfied' or not current(state,d)):
            graph.setdefault(d['consumer'], []).append(d['provider'])
    visiting, visited = set(), set()
    def visit(k):
        if k in visiting:
            raise ValueError('Outcome-wide dependency cycle; narrow the dependency to its affected activity.')
        if k in visited:
            return
        visiting.add(k)
        for other in graph.get(k, []):
            visit(other)
        visiting.remove(k)
        visited.add(k)
    for k in graph:
        visit(k)
    # Install only in this transaction so eligibility sees this proposed plan.
    state['delegation_plan'] = clean
    accept_dependencies(state,result.get('dependency_acceptances',[]),job,project)
    for identity in ready(state):
        observation=clean.setdefault('ready_observations',{}).get(identity)
        if not observation or observation['scope_revision']!=state['outcomes'][identity]['scope_revision']:
            clean['ready_observations'][identity]={'at':now(),'scope_revision':state['outcomes'][identity]['scope_revision']}
    assigned = [a['workstream_keys'][0] for a in result.get('assignments', [])]
    if len(set(assigned)) != len(assigned):
        raise ValueError('Do not assign the same owner twice in one portfolio dispatch.')
    choices = review.get('decisions', [])
    if not isinstance(choices, list) or len(choices) > 64:
        raise ValueError('Use at most 64 portfolio decisions.')
    decisions = {}
    for choice in choices:
        row = get(state, choice.get('outcome_key'))
        identity = row['key']
        if identity in decisions:
            raise ValueError('Duplicate portfolio decision.')
        action = choice.get('action')
        if action not in {'assign', 'continue', 'defer', 'wait', 'complete'}:
            raise ValueError('Choose a concrete portfolio disposition.')
        reason = text(choice.get('reason'), 'Assignment/serialization judgment', 4000)
        wake = choice.get('wake_on', '')
        if action in {'defer', 'wait'}:
            wake = text(wake, 'Wake-up condition', 2000)
        if action == 'assign' and identity not in assigned:
            raise ValueError('Selected independent work needs an assignment in this same response.')
        if identity in assigned and action != 'assign':
            raise ValueError('An assignment conflicts with its portfolio disposition.')
        if action == 'complete' and row.get('goal_attainment') != 'achieved' and row['status'] != 'complete':
            raise ValueError('Portfolio judgment cannot declare an unfinished goal complete.')
        active = any(j.get('outcome_key') == identity and j['status'] in LIVE for j in state['jobs'])
        if action == 'continue' and not active:
            raise ValueError('Continue must name actual active owner work.')
        if action == 'wait' and not (missing(state,identity) or any(
            d.get('outcome_key')==identity and d['status']=='pending' for d in state.get('decisions',[])) or any(
            d['consumer']==identity and d['status']=='open' for d in clean['dependencies'].values())):
            raise ValueError('A dependency wait must name an actual input contract or outstanding human request; use defer for a priority/resource judgment.')
        if identity in assigned and (active or missing(state, identity)):
            raise ValueError('An assigned owner is busy or its precise outcome dependency is unresolved.')
        decisions[identity] = {'outcome_key': identity, 'scope_revision': row['scope_revision'], 'action': action,
                               'reason': reason, 'wake_on': wake, 'at': now(), 'job_id': job['id'],
                               'requirement_bindings':bindings(state,row),
                               'scope_binding':__import__('fab_sync.web.scope',fromlist=['binding']).binding(state,row),
                               'input_states':{k:[d['status'],d.get('accepted_at'),d.get('superseded_by')]
                                    for k,d in clean['dependencies'].items() if d['consumer']==identity}}
    unaccounted = (set(unreviewed_ready(state)) | set(assigned)) - set(decisions)
    if unaccounted:
        raise ValueError('Account for ready independent outcomes, assigning them together or explaining serialization: '+', '.join(sorted(unaccounted)))
    clean['decisions'].update(decisions)
    clean.update(revision=previous['revision']+1, job_id=job['id'], at=now(),framework_revision=state['framework']['revision'])
    state.setdefault('delegation_history', []).append(deepcopy(clean))
    job['delegation_revision'] = clean['revision']


def accept_dependencies(state, updates, job, project):
    from .ownership import evidence
    if not isinstance(updates, list) or len(updates) > 32:
        raise ValueError('Use at most 32 dependency acceptances.')
    for update in updates:
        d = plan(state)['dependencies'].get(update.get('key'))
        if not d or update.get('expected_plan_revision') != plan(state)['revision']:
            raise ValueError('Review the current dependency contract before accepting it.')
        if d['status']=='superseded':raise ValueError('Accept the current dependency, not its superseded predecessor.')
        if job.get('outcome_key') and job['outcome_key'] != d['consumer']:
            raise ValueError('Only the consuming owner or assigner accepts this dependency.')
        if not current(state, d):
            raise ValueError('Dependency scope or requirements changed; review the affected contract.')
        evidence(state, update.get('references', []), project)
        acceptance = {'reason': text(update.get('reason'), 'Dependency acceptance evidence', 4000),
                      'references': deepcopy(update['references'])}
        from .communications import reference_versions
        acceptance['reference_versions']=reference_versions(state,acceptance['references'],project)
        if d['status'] == 'satisfied':
            if d['acceptance_result'] != acceptance:
                raise ValueError('This dependency already has different acceptance evidence.')
            continue
        d.update(status='satisfied', acceptance_result=acceptance, accepted_by=job['id'], accepted_at=now())


def metrics(state):
    """Observed effort and handoffs, never invented currency or quality scores."""
    totals = {'owner_elapsed_seconds': 0, 'coordination_elapsed_seconds': 0, 'central_checkpoints': 0,
              'native_subagent_records': 0, 'local_continuations': 0, 'failed_tasks': 0}
    for j in state['jobs']:
        if j.get('started_at') and j.get('finished_at'):
            elapsed = max(0, (datetime.fromisoformat(j['finished_at'])-datetime.fromisoformat(j['started_at'])).total_seconds())
            totals['owner_elapsed_seconds' if j.get('outcome_key') else 'coordination_elapsed_seconds'] += elapsed
        totals['central_checkpoints'] += bool(j.get('completion_handoff'))
        totals['native_subagent_records'] += len(j.get('subagents', []))
        totals['local_continuations'] += j.get('trigger') == 'local_continuation'
        totals['failed_tasks'] += j['status'] == 'failed'
    totals['achieved_outcomes'] = [k for k, r in state.get('outcomes', {}).items() if r.get('goal_attainment') == 'achieved']
    totals['ready_unassigned'] = ready(state)
    totals['observed_ready_waits']=[{'outcome_key':k,'first_observed_at':observation['at'],
        'observed_wait_seconds':max(0,(datetime.fromisoformat(now())-datetime.fromisoformat(observation['at'])).total_seconds())}
        for k in totals['ready_unassigned'] if (observation:=plan(state).get('ready_observations',{}).get(k))
        and observation['scope_revision']==state['outcomes'][k]['scope_revision']]
    totals['pending_returns'] = [{k: m.get(k) for k in ('id', 'task_id', 'at', 'terminal_state')}
                                for m in state.get('owner_returns', {}).values() if m['status'] == 'pending']
    totals['portfolio_dispatches'] = [
        {'task_id':j['id'],'outcome_key':j['outcome_key'],
         'decision_to_start_seconds':max(0,(datetime.fromisoformat(j['started_at'])-datetime.fromisoformat(h['at'])).total_seconds())}
        for h in state.get('delegation_history',[]) for j in state['jobs']
        if j.get('outcome_key') and j.get('parent')==h.get('job_id') and j.get('started_at')]
    totals['measurement_limits'] = 'Elapsed effort includes waits and overlapping sessions; it is not billed cost. Quality is evidenced per assigned acceptance criteria. Human effort and model cost are unknown unless recorded.'
    return totals


def context(state):
    return {'plan': deepcopy(plan(state)), 'ready_unassigned': ready(state),'unreviewed_ready':unreviewed_ready(state),
            'policy': 'Choose coherent outcome scopes for quality, total cost and elapsed delivery time. Dispatch selected independent owners together; explain concrete serialization. Preserve active boundaries and budgets.'}
