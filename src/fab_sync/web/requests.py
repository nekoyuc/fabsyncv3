"""Versioned human requests shared by the inbox and dependency plan."""
from copy import deepcopy
import json

from .reviews import validate_references
from .workspace import event, identifier, now

TIMINGS = {'now', 'next_access', 'event'}
INSTRUCTIONS = ('headline', 'summary', 'detail', 'options', 'references', 'human_action', 'request_timing', 'request_when', 'instruction_targets', 'review_target', 'proposed_action','request_kind','authority_area','applies_to')


def validate_target(state, target):
    if target is not None:
        from .framework import target_status
        if target_status(state, target) == 'outdated':
            raise ValueError('The requested framework proposal is not current. Save the proposal before issuing its review request.')


def instruction_targets(value, references):
    if not isinstance(value,list) or len(value)>3 or any(not isinstance(v,str) for v in value):
        raise ValueError('Select up to three instruction references')
    allowed={r['target'] for r in references if r.get('kind') in {'artifact','document'}}
    if any(target not in allowed for target in value):
        raise ValueError('Instruction targets must identify existing artifact or document references')
    return list(dict.fromkeys(value))


def clean_emphasis(value, texts):
    """Presentation hints never change instructions or make an otherwise valid task fail."""
    result = []
    if not isinstance(value, list):return result
    for item in value:
        if not isinstance(item, dict):continue
        field, phrase = item.get('field'), item.get('text')
        if not isinstance(field, str) or field not in {'summary','completion','when','reason'} or not isinstance(phrase, str):continue
        phrase = phrase.strip()
        if not phrase or len(phrase)>120 or len(phrase.split())>10 or phrase not in (texts.get(field) or ''):continue
        if any(r['field']==field and r['text']==phrase for r in result):continue
        if sum(r['field']==field for r in result)>=3:continue
        result.append({'field':field,'text':phrase})
    return result


def request_texts(row):
    return {'summary':row.get('summary',''), 'completion':row.get('human_action',{}).get('completion',''),
            'when':row.get('request_when',row.get('when','')), 'reason':row.get('followup_reason','')}


def lifecycle(state, row):
    if row.get('request_state'):
        return row['request_state']
    if row['status'] == 'pending':
        return 'needs_input'
    linked = next((p for p in state.get('coordination_plan', {}).get('prerequisites', [])
                   if p.get('decision_id') == row['id']), None)
    return 'submitted' if linked and linked['status'] == 'open' and linked['owner_type'] == 'human' else 'resolved'


def instruction(row):
    return {'revision': row.get('request_revision', 1), 'at': row.get('instructions_at', row.get('at')),
            **{k: deepcopy(row[k]) for k in INSTRUCTIONS if k in row}}


def ensure(state, row):
    row.setdefault('request_state', lifecycle(state, row))
    row.setdefault('request_revision', 1)
    row.setdefault('instruction_targets', [])
    row.setdefault('request_timing', 'now')
    row.setdefault('request_when', row.get('human_action', {}).get('when', ''))
    row.setdefault('instruction_history', [instruction(row)])
    if 'responses' not in row:
        row['responses'] = ([{'id': 'legacy-' + row['id'], 'revision': 1, 'answer': row['answer'],
                              'at': row.get('answered_at'), 'actor': row.get('answered_by', 'Human'),
                              'job_id': row.get('continuation_job_id')}]
                            if 'answer' in row else [])
    return row


def create(state, payload, channel, at=None):
    payload = deepcopy(payload)
    if state.get('app_version') == 3:
        from .contracts import human_input
        payload['request_kind']=human_input(payload)
        if not str(payload.get('detail') or payload.get('why_client') or payload.get('summary') or '').strip():
            raise ValueError('Explain the specific client decision or intervention needed.')
    if 'applies_to' in payload:
        from .contracts import identifier as activity_identifier
        targets = payload['applies_to']
        if not isinstance(targets, list) or len(targets) > 16:
            raise ValueError('A request can identify up to 16 affected activities.')
        seen = set()
        for target in targets:
            if not isinstance(target, dict) or set(target) != {'outcome_key', 'activity'}:
                raise ValueError('An affected activity needs its exact outcome and activity keys.')
            binding = (activity_identifier(target['outcome_key']), activity_identifier(target['activity'], 'Activity key'))
            if binding in seen:
                raise ValueError('A request names the same affected activity twice.')
            seen.add(binding)
    validate_target(state, payload.get('review_target'))
    if 'timing' in payload:payload['request_timing'] = payload.pop('timing')
    if 'when' in payload:payload['request_when'] = payload.pop('when')
    row = {**payload, 'id': identifier(), 'channel': channel, 'status': 'pending',
           'request_state': 'needs_input', 'at': at or now()}
    row['instruction_targets'] = instruction_targets(row.get('instruction_targets', []), row.get('references', []))
    ensure(state, row)
    row['attention_emphasis'] = clean_emphasis(row.get('attention_emphasis', []), request_texts(row))
    state['decisions'].append(row)
    return row


def revise(state, row, fields, reason, *, actor='Orchestrator', job_id=None):
    if state.get('app_version')==3:
        from .contracts import human_input
        human_input({**row,**fields})
    validate_target(state, fields.get('review_target', row.get('review_target')))
    ensure(state, row)
    changed = (any(row.get(k) != v for k, v in fields.items())
               or 'proposed_action' in fields and fields['proposed_action'] is None and bool(row.get('administrative_action_id')))
    if not changed and row['request_state'] == 'needs_input':
        return False
    from .administrative_actions import retire_current
    retire_current(state,row,'The request instructions were superseded.')
    row.update(deepcopy(fields))
    row.update(request_revision=row['request_revision'] + 1, instructions_at=now(),
               request_state='needs_input', status='pending', followup_reason=reason)
    row['instruction_history'].append({**instruction(row), 'reason': reason, 'actor': actor, 'job_id': job_id})
    event(state, 'orchestrator', 'Human request refreshed', row['headline'] + ' · ' + reason, 'decision')
    return True


def disposition(state, row, action, reason, *, references=(), job_id=None):
    ensure(state, row)
    target = 'resolved' if action == 'resolve' else 'withdrawn'
    if row['request_state'] == target and any(a['action'] == action for a in row.get('assessments', [])):
        return
    from .administrative_actions import retire_current
    retire_current(state,row,'The request was '+target+'.',pending_only=True)
    row.update(status='answered', request_state=target)
    row.setdefault('assessments', []).append({'action': action, 'reason': reason, 'at': now(),
        'response_at': row.get('answered_at', ''), 'revision': row['request_revision'],
        'references': deepcopy(list(references)), 'job_id': job_id})
    event(state, 'orchestrator', 'Human request ' + target, row['headline'] + ' · ' + reason, 'decision')


def record_response(state, row, answer, *, revision=None, at=None, job_id=None, submission_id=None,event_occurred=True):
    if row.get('requirement_amendment_id'):
        raise ValueError('Use the exact requirement-amendment review form; free text does not change canonical scope.')
    if row.get('goal_amendment_id'):
        raise ValueError('Use the exact goal-amendment decision form; a free-text answer cannot accept or dismiss it.')
    validate_target(state, row.get('review_target'))
    current = row.get('request_revision', 1)
    # Old clients may submit revision 1 only; refreshed requests always require a revision.
    if (revision is None and current != 1) or (revision is not None and (type(revision) is not int or revision != current)):
        raise ValueError('Request instructions changed. Your draft is kept; review the latest instructions before submitting again.')
    if lifecycle(state, row) != 'needs_input':
        raise ValueError('This request already has a response or is closed. Your draft is kept.')
    ensure(state, row)
    at = at or now()
    if type(event_occurred) is not bool:raise ValueError('event_occurred must be true or false.')
    if not event_occurred:
        if row.get('request_timing')!='event':raise ValueError('A status-only update is for a conditional event request.')
        from .administrative_actions import retire_current
        retire_current(state,row,'A newer human status update requires a fresh review.',pending_only=True)
        observation={'id':identifier(),'revision':current,'answer':answer,'at':at,'actor':'Human',
            'submission_id':submission_id,'event_occurred':False}
        row['responses'].append(observation);row['last_status_update']=deepcopy(observation)
        return
    from .administrative_actions import retire_current
    retire_current(state,row,'A newer human response requires a fresh review.',pending_only=True)
    row.update(status='answered', request_state='submitted', answer=answer, answered_at=at,
               answered_by='Human', continuation_job_id=job_id)
    row['responses'].append({'id': identifier(), 'revision': current, 'answer': answer, 'at': at,
                             'actor': 'Human', 'job_id': job_id, 'submission_id': submission_id})


def validate_update(update):
    if not isinstance(update, dict):
        raise ValueError('Invalid human request update')
    for key in ('id', 'reason'):
        if not isinstance(update.get(key), str) or not update[key].strip():
            raise ValueError('A request update needs its identifier and assessment reason')
    if type(update.get('expected_revision')) is not int or update['expected_revision'] < 1:
        raise ValueError('A request update needs the current instruction revision')
    if not isinstance(update.get('expected_response_at'), str):
        raise ValueError('Identify the exact human response being assessed')
    if update.get('action') not in {'refresh', 'defer', 'resolve', 'withdraw'}:
        raise ValueError('Invalid request assessment action')
    validate_references(update.get('references', []))
    if 'instruction_targets' in update:instruction_targets(update['instruction_targets'],update.get('references', []))
    if update['action'] in {'refresh', 'defer'}:
        for key in ('headline', 'summary', 'detail', 'when'):
            if not isinstance(update.get(key), str) or not update[key].strip() or len(update[key]) > 12000:
                raise ValueError('Refreshed requests need clear instructions and timing')
        if update.get('timing') not in TIMINGS or (update['action'] == 'defer' and update['timing'] == 'now'):
            raise ValueError('A deferred request needs an event or next-access condition')
        if not isinstance(update.get('options'), list) or any(not isinstance(o, str) for o in update['options']):
            raise ValueError('Invalid request options')


def apply_updates(state, updates, job):
    if updates and job['channel'] != 'orchestrator' and not job.get('outcome_key'):
        raise ValueError('Only the orchestrator assesses or refreshes human requests')
    seen = set()
    for update in updates:
        validate_update(update)
        if update['id'] in seen:
            raise ValueError('Assess each request once per result')
        seen.add(update['id'])
        row = next((d for d in state['decisions'] if d['id'] == update['id']), None)
        if row is None:
            raise ValueError('The human request no longer exists')
        if row.get('goal_amendment_id') or row.get('requirement_amendment_id'):
            raise ValueError('This exact amendment request can only be resolved by its assigning authority through the proposal decision.')
        if job.get('outcome_key') and (row.get('outcome_key')!=job['outcome_key'] or row.get('review_target')):
            raise ValueError('An outcome owner can assess only its own local requests; shared scope proposals belong to the orchestrator.')
        signature = json.dumps(update, sort_keys=True)
        if row.get('last_request_update') == signature:
            continue  # Re-delivery of the exact assessment is harmless.
        if row.get('request_revision', 1) != update['expected_revision'] or (row.get('answered_at') or '') != update['expected_response_at']:
            raise ValueError('The request or human reply changed during assessment; read the newer record')
        p = next((p for p in state.get('coordination_plan', {}).get('prerequisites', [])
                  if p.get('decision_id') == row['id']), None)
        if update['action'] in {'refresh', 'defer'}:
            if p and (p['status'] != 'open' or p['owner_type'] != 'human'):
                raise ValueError('An active human follow-up needs an open human prerequisite')
            fields = {k: deepcopy(update[k]) for k in ('headline', 'summary', 'detail', 'options', 'references')}
            if 'proposed_action' in update:fields['proposed_action']=deepcopy(update['proposed_action'])
            if 'review_target' in update:fields['review_target'] = deepcopy(update['review_target'])
            fields['instruction_targets'] = instruction_targets(update.get('instruction_targets', [v for v in row.get('instruction_targets',[]) if any(r['target']==v for r in update['references'])]),update['references'])
            fields.update(request_timing=update['timing'], request_when=update['when'], followup_reason=update['reason'])
            if p:
                from .coordination import affected
                fields['human_action'] = {'owner': p['owner'], 'action': update['summary'],
                    'completion': p['completion'], 'when': update['when'],
                    'affected_work': affected(state,p)}
            changed = revise(state, row, fields, update['reason'], actor=job.get('actor','Orchestrator'), job_id=job['id'])
            if changed:
                row.setdefault('assessments', []).append({'action':update['action'], 'reason':update['reason'], 'at':now(),
                    'response_at':update['expected_response_at'], 'revision':row['request_revision'],
                    'references':deepcopy(update['references']), 'job_id':job['id']})
            if p:
                p.update(title=row['headline'], action=row['summary'], when=row['request_when'],
                         timing=row['request_timing'], references=deepcopy(row['references']),
                         instruction_targets=deepcopy(row['instruction_targets']))
                if 'review_target' in row:p['review_target'] = deepcopy(row['review_target'])
        else:
            if p and p['status'] == 'open' and p['owner_type'] == 'human':
                raise ValueError('Resolve or reassign the prerequisite before closing its human request')
            disposition(state, row, update['action'], update['reason'], references=update.get('references', []), job_id=job['id'])
        row['attention_emphasis'] = clean_emphasis(update.get('attention_emphasis', row.get('attention_emphasis', [])), request_texts(row))
        row['last_request_update'] = signature
    for prerequisite in state.get('coordination_plan', {}).get('prerequisites', []):
        if prerequisite['status'] == 'open' and prerequisite['owner_type'] == 'human':
            decision = next((d for d in state['decisions'] if d['id'] == prerequisite.get('decision_id')), None)
            if decision is None or lifecycle(state, decision) in {'resolved', 'withdrawn'}:
                raise ValueError('An open human prerequisite needs an active or submitted request; explicitly refresh or resolve it')
    # Keep the latest history entry consistent with the canonical current plan.
    history = state.get('coordination_history', [])
    if history and history[-1].get('job_id') == job['id']:
        history[-1] = deepcopy(state['coordination_plan'])


def input_hold(state):
    control=state.get('project_control',{}).get('last_action')
    if control in {'stop','pause'}:return 'stopped' if control=='stop' else 'paused'
    if state.get('communication_control',{}).get('resume_required'):return 'coordination_interrupted'
    if any(j['status']=='stopping' for j in state.get('jobs',[])):return 'stopping'
    return None


def delivery_view(state, identity=None, legacy_job_id=None):
    delivery=next((d for d in state.get('outcome_outbox',[]) if d['id']==identity),None) if identity else None
    job=next((j for j in state.get('jobs',[]) if j['id']==(delivery or {}).get('job_id',legacy_job_id)
        or identity and (j.get('delivery_id')==identity or identity in j.get('delivery_ids',[]))),None)
    seen=set()
    while job and job.get('recovery_job_id') and job['id'] not in seen:
        seen.add(job['id']);job=next((j for j in state['jobs'] if j['id']==job['recovery_job_id']),job)
    status=job['status'] if job else {'pending':'pending','rejected':'failed','cancelled':'cancelled'}.get((delivery or {}).get('status'),'missing')
    if not job and status=='pending' and delivery.get('error'):status='waiting'
    reason=None
    if status in {'pending','waiting','held','queued'}:
        reason=input_hold(state)
        if reason:status='held'
        elif status=='held':reason='client_bound' if job.get('client_bound_reached') else 'framework_review' if job.get('framework_deferred') else 'held'
    return {'delivery_id':identity,'task_id':job['id'] if job else None,'status':status,'hold_reason':reason,
        'error':(job or delivery or {}).get('error','')}


def submission_delivery(state,receipt):
    items=[delivery_view(state,identity) for identity in receipt.get('delivery_ids',[])]
    statuses={d['status'] for d in items}
    status=next((s for s in ('running','stopping','queued','held','waiting','pending','failed','interrupted','cancelled','complete','missing') if s in statuses),'recorded')
    return {'status':status,'items':items}


def view(state, row):
    kind = lifecycle(state, row)
    linked = next((p for p in state.get('coordination_plan', {}).get('prerequisites', []) if p.get('decision_id') == row['id']), None)
    identity=row.get('response_delivery_id')
    if not identity:
        submission=(row.get('responses') or [{}])[-1].get('submission_id')
        receipt=state.get('answer_submissions',{}).get(submission,{}).get('receipt',{})
        route=row.get('outcome_key') if not row.get('review_target') else None
        identity=next((d['id'] for d in state.get('outcome_outbox',[]) if d['id'] in receipt.get('delivery_ids',[]) and d.get('outcome_key')==route),None)
    delivery=delivery_view(state,identity,row.get('continuation_job_id'))
    incomplete = kind == 'submitted' and delivery['status'] not in {'queued','running','stopping','held','pending'}
    if kind == 'needs_input':
        label = ('Follow-up requested' if row.get('responses') or row.get('answer') else 'Updated request') if row.get('request_revision', 1) > 1 else 'Your input needed'
    elif kind == 'submitted':
        label = 'Team assessment needed' if incomplete else 'Response submitted; awaiting team assessment'
    else:
        label = {'resolved': 'Resolved', 'withdrawn': 'Withdrawn'}[kind]
    affected_work = []
    for target in row.get('applies_to', []):
        outcome = state.get('outcomes', {}).get(target['outcome_key'], {})
        activity = next((a for a in outcome.get('workflow', {}).get('activities', [])
                         if a['key'] == target['activity']), {})
        affected_work.append(outcome.get('title', target['outcome_key']) + ' / '
                             + activity.get('title', target['activity']))
    return {'state': kind, 'label': label, 'revision': row.get('request_revision', 1),
            'timing': row.get('request_timing', linked.get('timing', 'now') if linked else 'now'),
            'when': row.get('request_when', row.get('human_action', {}).get('when', linked.get('when', '') if linked else '')),
            'assessment_needed': incomplete,'delivery':delivery,'affected_work':affected_work}
