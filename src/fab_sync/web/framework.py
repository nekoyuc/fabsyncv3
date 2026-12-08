"""Versioned project alignment, separate from scope acceptance and verification."""
from copy import deepcopy
import hashlib
import json
import re

from .workspace import event, identifier, now

FIELDS = ('purpose', 'scope', 'priorities', 'resources', 'checkpoint')


def content_hash(content):
    clean = deepcopy(content)
    # File labels added to read snapshots are presentation metadata, not edits.
    clean['sources'] = [{k: r[k] for k in ('kind', 'target', 'label') if k in r}
                        for r in clean.get('sources', [])]
    return hashlib.sha256(json.dumps(clean, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def proposal_token(proposal):
    if not proposal:
        return ''
    digest = content_hash(proposal['content'])
    identity = proposal.get('id') or hashlib.sha256(json.dumps(
        [proposal['based_on_revision'], proposal.get('at'), proposal.get('reason'), digest],
        ensure_ascii=False).encode()).hexdigest()[:16]
    return f"{identity}@{proposal.get('revision', 1)}:{digest}"


def review_target(proposal):
    return {'kind': 'framework_proposal', 'token': proposal_token(proposal)}


def target_status(state, target):
    if not isinstance(target, dict) or set(target) != {'kind', 'token'} or target.get('kind') != 'framework_proposal' or not isinstance(target.get('token'), str):
        raise ValueError('A framework review needs its exact saved proposal token')
    f = state.get('framework', {})
    token = target['token']
    if token and token == proposal_token(f.get('proposal')):
        return 'current'
    if any(p.get('token') == token and p.get('status') == 'adopted'
           and p.get('adopted_revision') == f.get('revision')
           and content_hash(p['content']) == content_hash(f['content'])
           for p in f.get('proposal_history', [])):
        return 'adopted'
    return 'outdated'


def _archive(framework, proposal, status, **extra):
    if proposal:
        framework.setdefault('proposal_history', []).append(
            {**deepcopy(proposal), 'token': proposal_token(proposal), 'status': status,
             'resolved_at': now(), **extra})


def snapshot_metadata(state):
    f = state['framework']
    f['content_hash'] = content_hash(f['content'])
    if f.get('proposal'):
        f['proposal']['token'] = proposal_token(f['proposal'])


def initial(brief=''):
    return {'revision': 0, 'aligned_revision': None, 'content': {
        'purpose': '', 'scope': brief, 'priorities': '', 'resources': '',
        'checkpoint': '', 'goals': [], 'sources': []}, 'history': [],
        'proposal': None, 'tracking': None, 'reviews': [], 'needs_coordination_review': True}


def aligned(state):
    f = state.get('framework', {})
    return bool(f.get('revision') and f.get('aligned_revision') == f['revision'])


def working_baseline(state):
    f=state.get('framework',{})
    if aligned(state):return {k:deepcopy(f[k]) for k in ('revision','content')}
    for saved in reversed(f.get('history',[])):
        if saved.get('revision') and saved.get('aligned_revision')==saved['revision']:
            return {k:deepcopy(saved[k]) for k in ('revision','content')}
    return None


def context_record(state):
    f = state.get('framework') or initial(state.get('brief', ''))
    # The complete history stays in the exported source, never in every agent prompt.
    result = {k: deepcopy(f[k]) for k in ('revision', 'aligned_revision', 'content',
            'proposal', 'tracking', 'needs_coordination_review')}
    if result['proposal']:
        result['proposal']['token'] = proposal_token(result['proposal'])
    if state.get('execution_model')=='outcomes':
        result['working_baseline']=working_baseline(state)
        result['draft_pending']=not aligned(state)
    delivery = f.get('review_delivery')
    if delivery:
        result['review_delivery'] = {k: deepcopy(delivery[k]) for k in
            ('id', 'job_id', 'status', 'at', 'error') if k in delivery}
    return result


def validate_content(content, state, project):
    required = {*FIELDS, 'goals', 'sources'}
    if not isinstance(content, dict) or not required <= set(content) or set(content) - required - {'source_note'}:
        raise ValueError('Use the complete project framework')
    result = {}
    for key in FIELDS:
        value = content[key]
        if not isinstance(value, str) or len(value) > 3000:
            raise ValueError(f'Framework {key} must be at most 3000 characters')
        result[key] = value.strip()
    # Older saved baselines remain valid without this optional provenance field.
    if 'source_note' in content:
        value = content['source_note']
        if not isinstance(value, str) or len(value) > 3000:
            raise ValueError('Framework source note must be at most 3000 characters')
        result['source_note'] = value.strip()
    goals = content['goals']
    if not isinstance(goals, list) or len(goals) > 8:
        raise ValueError('Use at most eight project goals')
    ids, requirements = set(), {r['id'] for r in state['requirements']}
    result['goals'] = []
    for goal in goals:
        if not isinstance(goal, dict) or set(goal) != {'id', 'title', 'outcome', 'validation', 'requirement_ids'}:
            raise ValueError('Each goal needs an ID, title, outcome, validation and requirement links')
        identity = goal['id']
        if not isinstance(identity, str) or not re.fullmatch('[a-zA-Z0-9_-]{1,40}', identity) or identity in ids:
            raise ValueError('Use unique stable goal IDs')
        ids.add(identity)
        row = {'id': identity}
        for key, limit in [('title', 200), ('outcome', 1500), ('validation', 2000)]:
            value = goal[key]
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError(f'Goal {key} must contain 1–{limit} characters')
            row[key] = value.strip()
        refs = goal['requirement_ids']
        if not isinstance(refs, list) or len(refs) > 30 or any(not isinstance(r, str) or r not in requirements for r in refs):
            raise ValueError('Link only existing project requirements')
        row['requirement_ids'] = list(dict.fromkeys(refs))
        result['goals'].append(row)
    from .reviews import validate_references
    validate_references(content['sources'])
    result['sources'] = deepcopy(content['sources'])
    for ref in result['sources']:
        if ref['kind'] in {'requirement', 'decision'}:
            if ref['target'] not in {r['id'] for r in state[ref['kind'] + 's']}:
                raise ValueError('Framework source record is unavailable')
        elif ref['kind'] == 'artifact':
            from .workspace import safe_file
            safe_file(project, ref['target'])
        elif ref['kind'] == 'document':
            from .documents import resolve
            resolve(state, ref['target'])
        elif ref['kind'] == 'external':
            if ref['target'] not in state.get('external_records', {}):
                raise ValueError('Framework exchange source is unavailable')
        elif ref['kind'] == 'web':
            pass  # URL syntax was validated above; a citation is not verification.
        else:
            raise ValueError('Use project decisions, requirements, exchanges, documents or artifacts as framework sources')
    if len(json.dumps(result, ensure_ascii=False)) > 22000:
        raise ValueError('Keep the project framework under 22000 characters')
    return result


def _expected(framework, data):
    value = data.get('expected_revision')
    if type(value) is not int or value != framework['revision']:
        raise ValueError('The framework changed. Reload it before saving your revision.')


def save(state, data, project, *, actor='Human designer', proposal=False):
    f = state.setdefault('framework', initial(state.get('brief', '')))
    _expected(f, data)
    content = validate_content(data.get('content'), state, project)
    if proposal:
        previous = f.get('proposal')
        reason = _text(data.get('reason'), 'Proposal rationale')
        if previous and content_hash(previous['content']) == content_hash(content) and previous['reason'] == reason:
            return previous  # Re-delivery does not create another version.
        if data.get('expected_proposal', '') != proposal_token(previous):
            raise ValueError('The pending framework proposal changed. Read its current token before replacing it.')
        _archive(f, previous, 'superseded', job_id=data.get('job_id'))
        f['proposal'] = {'id': previous.get('id', proposal_token(previous).split('@')[0]) if previous else identifier(),
                         'revision': previous.get('revision', 1) + 1 if previous else 1,
                         'content': content, 'based_on_revision': f['revision'],
                         'reason': _text(data.get('reason'), 'Proposal rationale'), 'at': now(), 'actor': actor}
        f['proposal']['token'] = proposal_token(f['proposal'])
        event(state, 'orchestrator', 'Framework revision proposed', f['proposal']['reason'])
        return f['proposal']
    if content_hash(content) == content_hash(f['content']):
        return
    if f['revision']:
        f['history'].append({k: deepcopy(f.get(k)) for k in
                             ('revision', 'content', 'aligned_revision', 'aligned_at', 'aligned_by', 'updated_at', 'updated_by', 'tracking')})
    _archive(f, f.get('proposal'), 'replaced_by_human_edit')
    f.update(content=content, revision=f['revision'] + 1, aligned_revision=None,
             updated_at=now(), updated_by=actor, proposal=None, needs_coordination_review=True)
    event(state, 'orchestrator', 'Project framework updated',
          f"Revision {f['revision']} · {actor}. Human alignment is pending; requirements and verification are unchanged.")


def _approve(state, project):
    """Record the human's agreement and complete reviews bound to this exact version."""
    f = state['framework']
    content = validate_content(f['content'], state, project)
    if not f['revision'] or not content['goals'] or any(not content[k] for k in FIELDS):
        raise ValueError('Complete the purpose, goals, scope, priorities, resources and checkpoint before approval. State unknown limits explicitly.')
    if f.get('proposal'):
        raise ValueError('Review the pending proposal before approving the current draft.')
    already_approved = aligned(state)
    stamp = now()
    if not already_approved:
        f.update(aligned_revision=f['revision'], aligned_at=stamp, aligned_by='Human designer', needs_coordination_review=True)
    tokens = set()
    history_updated = False
    for p in f.get('proposal_history', []):
        if (p['status'] == 'adopted' and p.get('adopted_revision') == f['revision']
                and content_hash(p['content']) == content_hash(content)):
            if p.get('approved_revision') != f['revision']:
                p.update(approved_revision=f['revision'], approved_at=stamp, approved_by='Human designer')
                history_updated = True
            tokens.add(p['token'])
    from .requests import lifecycle, record_response, disposition
    completed = []
    for d in state['decisions']:
        target = d.get('review_target') or {}
        if (target.get('kind') != 'framework_proposal' or target.get('token') not in tokens
                or lifecycle(state, d) not in {'needs_input', 'submitted'}):
            continue
        if lifecycle(state, d) == 'needs_input':
            record_response(state, d, f'Approved framework revision {f["revision"]}.',
                            revision=d.get('request_revision', 1), at=stamp)
        disposition(state, d, 'resolve', f'The human approved the exact framework in revision {f["revision"]}.')
        d['assessments'][-1]['actor'] = 'Human designer'
        completed.append(d['id'])
    plan = state.get('coordination_plan', {})
    changed = False
    for prerequisite in plan.get('prerequisites', []):
        if prerequisite.get('decision_id') in completed and prerequisite['status'] == 'open':
            prerequisite['status'] = 'resolved'
            prerequisite['references'] = [*prerequisite.get('references', []),
                {'kind': 'decision', 'target': prerequisite['decision_id'],
                 'label': f'Framework revision {f["revision"]} approved'}]
            changed = True
    if changed:
        open_keys = {p['key'] for p in plan['prerequisites'] if p['status'] == 'open'}
        for work in plan.get('workstreams', []):
            if work['status'] == 'blocked' and not open_keys.intersection(work['prerequisite_keys']):
                work['status'] = 'ready'
                outcome = state.get('outcomes', {}).get(work['key'])
                if outcome and outcome['status'] == 'blocked':
                    outcome['status'] = 'ready'
        plan.update(revision=plan['revision'] + 1, at=stamp, job_id=None, actor='Human designer')
        state.setdefault('coordination_history', []).append(deepcopy(plan))
    if completed:
        f['needs_coordination_review'] = True
    if not already_approved or history_updated or completed:
        event(state, 'orchestrator', 'Project framework approved', f'Human approved revision {f["revision"]}.')
    return {'revision': f['revision'], 'approved': True, 'completed_reviews': completed}


def action(state, data, project):
    f = state.setdefault('framework', initial(state.get('brief', '')))
    operation = data.get('operation')
    if operation == 'approve-proposal' and not f.get('proposal') and aligned(state):
        for previous in f.get('proposal_history', []):
            if (previous.get('token') == data.get('expected_proposal')
                    and previous.get('based_on_revision') == data.get('expected_revision')
                    and previous.get('approved_revision') == f['revision']
                    and content_hash(previous['content']) == content_hash(f['content'])):
                return {'revision': f['revision'], 'approved': True, 'completed_reviews': []}
    _expected(f, data)
    if operation in {'approve-proposal', 'approve', 'save-and-approve'}:
        # Keep saving, agreement and the exact-version handoff atomic even outside SQLite.
        candidate = deepcopy(state)
        current = candidate['framework']
        if operation == 'approve-proposal':
            p = current.get('proposal')
            if not p or p['based_on_revision'] != current['revision'] or data.get('expected_proposal') != proposal_token(p):
                raise ValueError('The proposal changed. Refresh and review the current proposal before approving it.')
            current['proposal'] = None
            save(candidate, {**data, 'content': p['content']}, project)
            _archive(current, p, 'adopted', adopted_revision=current['revision'])
        elif operation == 'save-and-approve':
            if data.get('expected_proposal', '') != proposal_token(current.get('proposal')):
                raise ValueError('The pending proposal changed. Refresh before saving your framework.')
            save(candidate, data, project)
        elif data.get('expected_content_hash') != content_hash(current['content']):
            raise ValueError('The framework content changed. Refresh and review the current draft before approving it.')
        result = _approve(candidate, project)
        state.clear(); state.update(candidate)
        return result
    if operation == 'retry-review':
        delivery = f.get('review_delivery')
        if not delivery or delivery['status'] != 'blocked' or data.get('delivery_id') != delivery['id']:
            raise ValueError('The saved review delivery changed. Refresh before retrying.')
        deliver_review(state, delivery['payload'], {'id': delivery['job_id'], 'channel': 'orchestrator',
                       'framework_revision': delivery['payload'].get('framework_revision', f['revision'])},
                       project, retry=True)
        return
    if operation == 'save':
        if data.get('expected_proposal', '') != proposal_token(f.get('proposal')):
            raise ValueError('The pending proposal changed. Refresh before editing the framework.')
        save(state, data, project)
    elif operation == 'align':
        content = f['content']
        if not f['revision'] or not content['goals'] or any(not content[k] for k in FIELDS):
            raise ValueError('Record the purpose, goals, scope, priorities, resources and next checkpoint before alignment. State unknown limits explicitly.')
        if f.get('proposal'):
            raise ValueError('Review or dismiss the proposed revision before recording alignment')
        if aligned(state):
            return
        f.update(aligned_revision=f['revision'], aligned_at=now(), aligned_by='Human designer', needs_coordination_review=True)
        event(state, 'orchestrator', 'Project framework aligned',
              f"Human agreed revision {f['revision']}. This does not accept requirements, verify results or resume work.")
    elif operation == 'adopt-proposal':
        p = f.get('proposal')
        if not p or p['based_on_revision'] != f['revision'] or data.get('expected_proposal') != proposal_token(p):
            raise ValueError('The proposal changed. Refresh and review the current proposal before adopting it.')
        f['proposal'] = None
        save(state, {**data, 'content': p['content']}, project)
        _archive(f, p, 'adopted', adopted_revision=f['revision'])
    elif operation == 'dismiss-proposal':
        if not f.get('proposal') or data.get('expected_proposal') != proposal_token(f['proposal']):
            raise ValueError('The proposal changed. Refresh before dismissing it.')
        _archive(f, f['proposal'], 'dismissed')
        f['proposal'] = None
        event(state, 'orchestrator', 'Framework proposal dismissed', 'Recorded by a human designer.')
    else:
        raise ValueError('Unknown framework operation')


def deliver_review(state, result, job, project, *, retry=False):
    """Commit a proposal and its human handoff together; keep other completed work."""
    from .requests import create, apply_updates
    from .coordination import apply_plan, expand_patch
    payload = {k: deepcopy(result.get(k, [])) for k in
               ('framework_proposals', 'decisions', 'coordination_plans', 'coordination_patches', 'request_updates', 'outcome_amendment_reviews')}
    if payload['coordination_plans'] and payload['coordination_patches']:
        raise ValueError('Return either a full coordination plan or a partial update, not both.')
    payload['framework_revision'] = job.get('framework_revision', state['framework']['revision'])
    guarded = bool(payload['framework_proposals'] or payload['outcome_amendment_reviews']) or any(
        r.get('proposed_action') for key in ('decisions','request_updates') for r in payload[key]) or any(
        r.get('review_target') for key in ('decisions', 'request_updates') for r in payload[key]) or any(
        p.get('review_target') for plan in [*payload['coordination_plans'],*payload['coordination_patches']] for p in plan.get('prerequisites', [])) or any(
        d.get('review_target') and (payload['coordination_plans'] or payload['coordination_patches'] or any(u.get('id') == d['id'] for u in payload['request_updates']))
        for d in state.get('decisions', []))
    candidate = deepcopy(state) if guarded else state
    submitted = None
    try:
        from .ownership import review as review_outcome_amendment
        for amendment in payload['outcome_amendment_reviews']:
            review_outcome_amendment(candidate,amendment,job)
        for proposal in payload['framework_proposals']:
            submitted = save(candidate, {**proposal, 'job_id': job['id']}, project, actor='Orchestrator', proposal=True)
        def bind(row):
            target = row.get('review_target')
            if target is not None and not isinstance(target, dict):
                raise ValueError('A framework review needs its exact saved proposal token')
            if target and target.get('token') == 'submitted':
                if not submitted:
                    raise ValueError('This review refers to a proposal that was not submitted in this report')
                row['review_target'] = review_target(submitted)
        prepared = deepcopy(payload)
        prepared['coordination_plans'].extend(expand_patch(candidate,p) for p in prepared['coordination_patches'])
        for key in ('decisions', 'request_updates'):
            for row in prepared[key]:bind(row)
        for plan in prepared['coordination_plans']:
            for row in plan.get('prerequisites', []):bind(row)
        for decision in prepared['decisions']:
            if job.get('outcome_key'):decision['outcome_key']=job['outcome_key']
            if 'applies_to' in decision:decision['origin_job_id']=job['id']
            request=create(candidate, decision, job['channel'])
            if decision.get('proposed_action'):
                if job['channel']!='orchestrator' or job.get('outcome_key'):
                    raise ValueError('Only the assigner proposes administrative actions; owners keep their own reports.')
                from .administrative_actions import prepare
                prepare(candidate,{'request_id':request['id'],'expected_request_revision':request['request_revision'],
                    'operation':decision['proposed_action']},project,maximum=job.get('max_account_effort_seconds',86400))

        for plan in prepared['coordination_plans']:
            if payload['framework_revision'] != candidate['framework']['revision']:
                if candidate.get('app_version')==3:
                    from .scope import check_plan
                    check_plan(candidate,job,plan)
                else:
                    event(candidate, job['channel'], 'Dependency review deferred', 'The framework changed during this turn; newer alignment takes precedence.')
                    continue
            apply_plan(candidate, plan, job, result.get('assignments', []), prepared['request_updates'])
        for decision in prepared['decisions']:
            for target in decision.get('applies_to', []):
                if target['outcome_key'] not in candidate.get('outcomes', {}):
                    raise ValueError('An affected activity must name an established or proposed outcome.')
                if job.get('outcome_key') and target['outcome_key'] != job['outcome_key']:
                    raise ValueError('Owners can ask for client input on their own activities.')
        apply_updates(candidate, prepared['request_updates'], job)
        for update in prepared['request_updates']:
            if update.get('proposed_action'):
                if job['channel']!='orchestrator' or job.get('outcome_key') or update['action']!='refresh':
                    raise ValueError('Only the assigner may refresh a human action proposal.')
                from .administrative_actions import prepare
                request=next(q for q in candidate['decisions'] if q['id']==update['id'])
                prepare(candidate,{'request_id':request['id'],'expected_request_revision':request['request_revision'],
                    'operation':update['proposed_action']},project,maximum=job.get('max_account_effort_seconds',86400))

    except (ValueError, OSError) as exc:
        if not guarded or retry:
            raise
        delivery = {'id': identifier(), 'job_id': job['id'], 'status': 'blocked', 'at': now(),
                    'error': str(exc), 'payload': payload}
        f = state['framework']
        if f.get('review_delivery'):f.setdefault('delivery_history', []).append(deepcopy(f['review_delivery']))
        f['review_delivery'] = delivery
        event(state, 'orchestrator', 'Framework review delivery blocked',
              str(exc) + '\nCompleted work is saved. The proposal and its review requests were not issued together.')
        return delivery
    if guarded:
        f = candidate['framework']
        if f.get('review_delivery'):f.setdefault('delivery_history', []).append(deepcopy(f['review_delivery']))
        delivery = {'id': identifier(), 'job_id': job['id'], 'status': 'delivered', 'at': now()}
        f['review_delivery'] = delivery
        state.clear();state.update(candidate)
        return delivery
    return None


def _text(value, label):
    if not isinstance(value, str) or not value.strip() or len(value) > 3000:
        raise ValueError(f'{label} must contain 1–3000 characters')
    return value.strip()


def editorial_correction(state, data, project):
    """Apply an explicitly reviewed maintenance manifest, never an agent/API action.

    Callers must review semantic equivalence. Exact before-text and revision guards
    prevent applying that review to different content. Scope decisions stay intact.
    """
    f = state['framework']
    _expected(f, data)
    if f.get('proposal'):
        raise ValueError('Review the pending framework proposal before correcting wording')
    if any(j['status'] in {'queued', 'running', 'stopping'}
           for j in state.get('jobs', []) + state.get('guide_jobs', [])):
        raise ValueError('Wait for project tasks to finish before correcting wording')
    reason, prompt = _text(data.get('reason'), 'Editorial reason'), _text(data.get('prompt'), 'Context prompt')
    changes, requirements = data.get('framework_changes', []), data.get('requirement_changes', [])
    if not isinstance(changes, list) or not isinstance(requirements, list) or not changes and not requirements:
        raise ValueError('List the exact editorial corrections')
    content, seen, recorded = deepcopy(f['content']), set(), []
    for change in changes:
        field = change['field']
        if field in seen:
            raise ValueError('List each editorial field once')
        seen.add(field)
        if field in {*FIELDS, 'source_note'}:
            target, key, label = content, field, field.replace('_', ' ').capitalize()
        else:
            match = re.fullmatch(r'goals\.([a-zA-Z0-9_-]+)\.(outcome|validation)', field)
            if not match:
                raise ValueError('Editorial changes may only clarify existing text fields')
            target = next((g for g in content['goals'] if g['id'] == match[1]), None)
            if target is None:
                raise ValueError('Editorial goal is unavailable')
            key, label = match[2], f'Goal {match[1]} · {match[2]}'
        before, after = change['before'], change['after']
        if not isinstance(before, str) or not isinstance(after, str) or before == after:
            raise ValueError('Each editorial correction needs different before/after text')
        if target.get(key, '') != before:
            raise ValueError(f'Editorial source changed: {field}')
        target[key] = after
        recorded.append({'label': label, 'field': field, 'before': before, 'after': after})
    validate_content(content, state, project)
    edits, seen = [], set()
    for change in requirements:
        identity = change['id']
        if identity in seen:
            raise ValueError('List each requirement once')
        seen.add(identity)
        row = next((r for r in state['requirements'] if r['id'] == identity), None)
        if (not row or row['text'] != change['before'] or row['status'] != change['expected_status']):
            raise ValueError('The requirement wording or scope decision changed')
        after = change['after']
        if not isinstance(after, str) or not after.strip() or len(after) > 12000 or after == row['text']:
            raise ValueError('Use a nonempty corrected requirement text')
        edits.append((row, after))
        recorded.append({'label': f'Requirement {identity}', 'before': row['text'], 'after': after})
    at, actor = now(), 'Human-authorized editorial correction (Codex)'
    for row, after in edits:
        row.setdefault('editorial_history', []).append({'at': at, 'actor': actor,
            'reason': reason, 'prompt': prompt, 'before': row['text'], 'after': after})
        row['text'] = after
    f['content'] = content
    f.setdefault('editorial_history', []).append({'at': at, 'actor': actor,
        'revision': f['revision'], 'reason': reason, 'prompt': prompt, 'changes': recorded})
    event(state, 'orchestrator', 'Framework wording clarified',
          reason + '\nEditorial correction only; scope decisions, framework alignment and task state are preserved.')


def review(state, data, job):
    """Orchestrator tracking cannot change the agreed framework or requirements."""
    if job['channel'] != 'orchestrator':
        raise ValueError('Only the orchestrator tracks the project framework')
    f = state.setdefault('framework', initial(state.get('brief', '')))
    _expected(f, data)
    tracking = {k: _text(data.get(k), k) for k in ('focus', 'rationale', 'progress', 'resource_note', 'checkpoint')}
    actions = data.get('held_tasks', [])
    if not isinstance(actions, list) or len(actions) > (32 if state.get('execution_model')=='outcomes' else 16):
        raise ValueError('Invalid held-task review')
    seen = set()
    released = []
    planned = []
    for item in actions:
        identity = item.get('id') if isinstance(item, dict) else None
        row = next((j for j in state['jobs'] if j['id'] == identity), None)
        if not isinstance(identity, str) or identity in seen or not row or row['status'] != 'held' or item.get('action') not in {'continue', 'defer', 'cancel'}:
            raise ValueError('Review each existing held task once')
        seen.add(identity)
        reason = _text(item.get('reason'), 'Held-task rationale')
        if state.get('execution_model')=='outcomes' and row.get('outcome_key'):
            if item['action']=='continue':
                from .outcomes import can_run,get
                can_run(state,get(state,row['outcome_key']))
        elif item['action'] != 'defer' and not aligned(state):
            raise ValueError('Human framework alignment is required before releasing or replacing held work')
        planned.append((item, row, identity, reason))
    for item, row, identity, reason in planned:
        if item['action'] == 'continue' and state.get('project_control', {}).get('last_action') != 'pause':
            row.update(status='queued', resumed_at=now(), framework_review=reason, framework_deferred=False)
            released.append(deepcopy(row))
        elif item['action'] == 'cancel':
            row.update(status='cancelled', finished_at=now(), framework_review=reason)
        else:
            row.update(framework_deferred=True, framework_review=reason)
        event(state, 'orchestrator', 'Held work reviewed', f"{identity} · {item['action']} · {reason}")
    tracking.update(framework_revision=f['revision'], at=now(), job_id=job['id'], held_tasks=deepcopy(actions))
    f['tracking'] = tracking
    f.setdefault('reviews', []).append(deepcopy(tracking))
    f['needs_coordination_review'] = (not aligned(state) and not (state.get('execution_model')=='outcomes' and working_baseline(state))) or any(
        j['status'] == 'held' and not j.get('framework_deferred') for j in state['jobs'])
    event(state, 'orchestrator', 'Project framework reviewed', tracking['focus'] + '\n' + tracking['rationale'])
    return released
