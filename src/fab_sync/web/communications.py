"""Durable owner returns and coordination responsibility; transport never retries work."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json

from .workspace import now, text, event

LIVE={'queued','running','held','stopping'}
TERMINAL={'complete','failed','interrupted','cancelled','rejected','status_unknown'}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def inbox(state):
    return state.setdefault('owner_returns',{})


def owner_status(state,job,data):
    """An owner-authored statement, separate from application delivery receipts."""
    if (not job.get('outcome_key') or data.get('task_id')!=job['id']
        or data.get('scope_revision')!=job.get('outcome_scope_revision')
        or state['outcomes'][job['outcome_key']]['scope_revision']!=job['outcome_scope_revision']):
        raise ValueError('An owner status event must name its own exact assigned boundary.')
    kind=data.get('state')
    if kind not in {'accepted','rejected','progress'}:raise ValueError('Invalid owner status.')
    inputs=data.get('missing_inputs',[])
    if not isinstance(inputs,list) or len(inputs)>16:raise ValueError('Use at most 16 missing inputs.')
    body={'state':kind,'summary':text(data.get('summary'),'Owner acceptance/progress',4000),
          'missing_inputs':[text(v,'Precise missing input',2000) for v in inputs], 'scope_revision':data['scope_revision']}
    if data.get('effort_estimate') is not None:
        from .effort import estimate
        body['effort_estimate']=estimate(data['effort_estimate'])
    identity=digest(body)
    if any(e['id']==identity for e in job.get('owner_status_events',[])):return
    if kind in {'accepted','rejected'}:
        if job.get('owner_acceptance'):
            raise ValueError('The assignment already has an owner acceptance/rejection; report progress or a boundary issue.')
        job['owner_acceptance']={**deepcopy(body),'at':now()}
    elif not job.get('owner_acceptance') or job['owner_acceptance']['state']!='accepted':
        raise ValueError('State acceptance or rejection before reporting owner progress.')
    job.setdefault('owner_status_events',[]).append({**body,'id':identity,'at':now()})
    if 'effort_estimate' in body:job['effort_estimate']=deepcopy(body['effort_estimate'])


def publish(state, identity, **body):
    messages=inbox(state)
    if identity not in messages:
        messages[identity]={'id':identity,'at':now(),'status':'pending',**deepcopy(body)}
    return messages[identity]


def attention(state, identity, reason, *, interrupted=False):
    """An application notice remains visible when the coordinator cannot respond."""
    notices=state.setdefault('communication_alerts',{})
    if identity in notices:return notices[identity]
    if state.get('app_version')==3:
        notice={'id':identity,'reason':reason,'at':now(),'status':'open',
            'owner':'Application recovery','kind':'operational','interrupted':interrupted}
        notices[identity]=notice
        event(state,'orchestrator','Internal recovery needs attention',reason,'error')
        return notice
    from .requests import create
    request=create(state,{'headline':'Project coordination needs attention','summary':reason,
        'detail':'Review the saved operational state.','options':[],'references':[]},'orchestrator')
    notice={'id':identity,'reason':reason,'request_id':request['id'],'at':now(),'status':'open'}
    notices[identity]=notice
    return notice


def record_returns(state):
    for j in state.get('jobs',[]):
        if not j.get('communication_version') or j['status'] not in TERMINAL:continue
        if not j.get('outcome_key'):
            if j['status'] in {'failed','interrupted'}:
                attention(state,'coordinator:'+j['id'],
                    'The orchestrator could not finish coordinating: '+str(j.get('error') or j['status'])[:1800],
                    interrupted=j['status']=='interrupted')
            continue
        result=j.get('completion_result') or j.get('saved_outcome_update') or {}
        elapsed=(datetime.fromisoformat(j['finished_at'])-datetime.fromisoformat(j['started_at'])).total_seconds() if j.get('finished_at') and j.get('started_at') else 0
        publish(state,'return:'+j['id'],task_id=j['id'],outcome_key=j['outcome_key'],
            owner=j.get('owner_label') or j['channel'],terminal_state=j['status'],
            summary=j.get('summary') or 'The application recorded an assignment ending without a valid owner response.',
            error=j.get('error') or j.get('outcome_delivery_error',''),
            result_available=bool(j.get('completion_result')),references=result.get('references',[]),
            execution_unsettled=j.get('execution_unsettled',False),
            output_directory=j.get('writable_directory'),framework_revision=j.get('framework_revision'),
            scope_revision=j.get('outcome_scope_revision'),requirement_tokens=j.get('requirement_tokens',{}),
            remaining_seconds=max(0,j.get('task_time_limit',0)-elapsed) if j.get('task_time_limit') else None,
            continuing=bool(j.get('continuation_delivery_id')))


def reconcile_bounded_round(state):
    """Give a drained explicit working round one decision about what comes next."""
    disposition=state.get('coordination_disposition',{})
    source=disposition.get('job_id')
    if state.get('app_version')!=3 or not source or disposition.get('state')!='working' or disposition.get('wait_for'):
        return
    if (state.get('is_example') or state.get('communication_control',{}).get('resume_required')
            or state.get('project_control',{}).get('last_action') in {'pause','stop'}):
        return
    revision=disposition.get('framework_revision')
    if revision is not None and revision!=state.get('framework',{}).get('revision'):
        return
    requirement_tokens=disposition.get('requirement_tokens')
    if requirement_tokens is not None:
        from .requirement_amendments import token
        if requirement_tokens!={r['id']:token(r) for r in state.get('requirements',[])}:
            return
    jobs=state['jobs']
    outbox=state.get('outcome_outbox',[])
    if (any(j['status'] in LIVE or j.get('execution_unsettled') for j in jobs)
            or any(d['status']=='pending' for d in outbox)
            or any(j['status'] in {'awaiting_receipt','received','running','blocked','needs_input'}
                   for j in state.get('external_owner_jobs',{}).values())):
        return
    identity='bounded-round-'+source
    if any(d['id']==identity for d in outbox):
        return

    from .completion import bounded_contribution
    roots={}
    ends={}
    for job in jobs:
        if not job.get('outcome_key') or not bounded_contribution(job):
            continue
        if job.get('parent')==source and job.get('trigger')=='outcome_followup':
            root=job['id']
        elif job.get('trigger')=='local_continuation' and job.get('continuation_of') in roots:
            root=roots[job['continuation_of']]
        else:
            continue
        roots[job['id']]=root
        ends[root]=job

    reviewed={m['task_id'] for m in inbox(state).values() if m.get('review_delivery_id')}
    reviewed.update(d.get('parent') for d in outbox if d.get('trigger') in {
        'outcome_issue','completion_checkpoint','checkpoint_reconciliation','execution_reconciliation',
        'effort_review','coordination_recovery','stalled_owner'})
    covered={root for task,root in roots.items() if task in reviewed}
    finished=[j for root,j in ends.items() if root not in covered and j['status']=='complete'
              and j.get('started_at') and j.get('completion_result') and not j.get('outcome_delivery_error')
              and not j.get('continuation_delivery_id')]
    if not finished:
        return
    evidence=[{'task_id':j['id'],'outcome_key':j['outcome_key'],'summary':j.get('summary'),
               'references':j['completion_result'].get('references',[])} for j in finished]
    from .outcomes import stage
    delivery=stage(state,'The assignments you started in this working round have settled. Assess these exact '
        'bounded contributions together and choose the next useful authorized work or record the current named wait. '
        'Carry out the saved plan’s next handoff if it still applies within existing authority. '
        'Preserve the standing outcomes and independent activity waits. Avoid repeating completed work.\n'
        +'Saved next action: '+(disposition.get('wake_on') or 'No further action was recorded.')+'\n'
        +json.dumps(evidence,ensure_ascii=False), identity=identity,trigger='bounded_round',parent=source)
    delivery['communication_version']=1
    return delivery


def reconcile(state):
    """Coalesce ordinary returns; failures/checkpoints are consequential inputs."""
    record_returns(state)
    if state.get('is_example') or state.get('communication_control',{}).get('resume_required'):return
    if state.get('project_control',{}).get('last_action') in {'stop','pause'}:return
    from .assignment_waits import matches_return
    waits=state.get('coordination_disposition',{}).get('wait_for',[])
    pending=[]
    for message in inbox(state).values():
        if message['status']!='pending' or message.get('review_delivery_id'):continue
        j=next((j for j in state['jobs'] if j['id']==message['task_id']),{})
        if message.get('continuing'):
            message.update(status='recorded',disposition='Owner continues the same authorized assignment.');continue
        named=any(w['kind']=='owner_return' and matches_return(state,j,w['id']) for w in waits)
        from .completion import _owned_wait
        row=state.get('outcomes',{}).get(message.get('outcome_key'))
        if message['terminal_state']=='complete' and row and not named and _owned_wait(state,row):
            message.update(status='recorded',disposition='The named human/assigner request or dependency already owns the next action.');continue
        handoff=j.get('completion_handoff')
        existing=next((d for d in state.get('outcome_outbox',[]) if
            (handoff and d['id']==handoff.get('delivery_id')) or d['id']==j.get('execution_reconciliation_id')
            or d['id']==j.get('effort_review_delivery_id')
            or (d.get('parent')==j.get('id') and d.get('trigger')=='outcome_issue')),None)
        if existing:
            message['review_delivery_id']=existing['id'];continue
        if state.get('app_version')==3 and message['terminal_state']=='complete' and not message.get('error'):
            meaningful=bool(row and row.get('goal_attainment')=='achieved' and j.get('completion_scope')!='bounded_contribution')
            if not meaningful and not named:
                message.update(status='recorded',disposition='Routine owner progress saved locally; no shared decision or changed dependency.')
                continue
        pending.append(message)
    if not pending:
        reconcile_bounded_round(state)
        return
    if any(j['status'] in LIVE and j['channel']=='orchestrator' for j in state['jobs']):return
    urgent=any(m['terminal_state']!='complete' or m.get('error') for m in pending)
    if not urgent and any(j['status'] in LIVE and j.get('outcome_key') for j in state['jobs']):return
    from .outcomes import stage
    messages=pending[:20]
    identity='returns-'+digest([m['id'] for m in messages])[:24]
    delivery=stage(state,'Assess these durable owner returns against CURRENT goals and accepted requirements. '
        'Read the exact saved evidence; an absent final response does not erase partial files or establish goal failure. '
        'Use judgment to select authorized next work, request a necessary human decision, or record a named wait/deferral '
        'and its wake-up condition. Acknowledge and disposition these returns. Never automatically replay failed work, '
        +('repeat completed checks or infer new external authority. Internal effort allocations may be revised by the orchestrator within client hard bounds.\n' if state.get('app_version')==3 else 'repeat completed checks or extend an effort/operation allowance.\n')
        +json.dumps([{k:v for k,v in m.items() if k not in {'requirement_tokens','status'}} for m in messages],ensure_ascii=False),
        identity=identity,trigger='owner_returns',parent=messages[0]['task_id'])
    delivery['return_message_ids']=[m['id'] for m in messages]
    for m in messages:m['review_delivery_id']=identity


def prepare(state,job):
    if not job.get('outcome_key'):
        if 'coordination_return_ids' in job:
            from .coordination_batch import UNASSESSED
            job['return_message_ids']=[i for i in job['coordination_return_ids'] if inbox(state).get(i,{}).get('status') in UNASSESSED]
        else:
            job['return_message_ids']=[m['id'] for m in inbox(state).values() if m['status']=='pending'][:20]
        for identity in job['return_message_ids']:
            inbox(state)[identity].setdefault('received_by',[]).append(job['id'])


def adopt_open_failures(state):
    """Explicit human restart may reconcile legacy failures, never replay their work."""
    for row in state.get('outcomes',{}).values():
        latest=next((j for j in reversed(state['jobs']) if j.get('outcome_key')==row['key']),None)
        if latest and latest['status'] in {'failed','interrupted'} and row['status']!='complete':
            latest.setdefault('communication_version',1)
    record_returns(state)


def settle_linked(state):
    """Existing explicit checkpoints share the same return instead of a second review."""
    for message in inbox(state).values():
        if message['status']!='pending':continue
        original=next((j for j in state['jobs'] if j['id']==message['task_id']),{})
        handoff=original.get('completion_handoff',{})
        if handoff.get('status')=='reviewed':
            message.update(status='assessed',assessed_by=handoff.get('review_job_id'),
                disposition=handoff.get('reason') or handoff.get('disposition'),assessed_at=now())


def activity_scoped_request(state, request):
    """Recognize direct activity scope and older requests linked only to future activities."""
    if request.get('applies_to'):
        return True
    plan=state.get('coordination_plan',{})
    identity=request.get('id')
    key=request.get('coordination_key')
    for prerequisite in plan.get('prerequisites',[]):
        decision=prerequisite.get('decision_id')
        prerequisite_key=prerequisite.get('key')
        if not ((identity and identity==decision) or (not decision and key and key==prerequisite_key)):
            continue
        return bool(prerequisite.get('applies_to') and not any(
            prerequisite_key in work.get('prerequisite_keys',[]) for work in plan.get('workstreams',[])))
    return False


def pending_project_input(state, request):
    """Report project-level candidates without upgrading a local question to a gate."""
    return (request['status']=='pending'
            and (state.get('execution_model')!='outcomes' or request.get('request_timing','now')!='event')
            and (state.get('app_version')!=3 or ('applies_to' not in request and not activity_scoped_request(state,request))))


def bind_submitted_request(disposition, issued):
    """Replace the turn-local alias before validating or persisting the disposition."""
    if not isinstance(disposition,dict) or not isinstance(disposition.get('wait_for'),list):
        return disposition
    waits=deepcopy(disposition['wait_for'])
    for wait in waits:
        if isinstance(wait,dict) and wait.get('kind')=='human_response' and wait.get('id')=='submitted':
            eligible=[d for d in issued if not d['applies_to']]
            if len(eligible)!=1:
                raise ValueError('A submitted project wait must name exactly one new client question with empty applies_to.')
            wait['id']=eligible[0]['id']
    return {**disposition,'wait_for':waits}


def finish(state,result,job):
    if job.get('outcome_key'):return
    batch=bool(job.get('coordination_inputs'))
    from .coordination_batch import UNASSESSED
    open_statuses=UNASSESSED if batch else {'pending'}
    messages=[inbox(state)[i] for i in job.get('return_message_ids',[]) if i in inbox(state) and inbox(state)[i]['status'] in open_statuses]
    from .coordination import workstream_changes
    changed={w['key'] for w in workstream_changes(result)}
    assigned={k for a in result.get('assignments',[]) for k in a.get('workstream_keys',[])}
    native=state.get('app_version')==3 and job.get('execution_contract_version')==3
    decisions=result.get('decisions',[])
    native_questions=native and any('applies_to' in d for d in decisions)
    pending=[d for d in state.get('decisions',[]) if d['status']=='pending']
    issued=[d for d in pending if native_questions and d.get('origin_job_id')==job['id'] and 'applies_to' in d]
    requests={d.get('outcome_key') for d in pending if not native or 'applies_to' not in d}
    request_activities={(t['outcome_key'],t['activity']) for d in issued for t in d['applies_to']}
    disposition=result.get('coordination_disposition')
    if state.get('app_version')==3 and not native_questions and disposition is None and decisions and not assigned:
        legacy=[d for d in pending if 'applies_to' not in d and not activity_scoped_request(state,d) and any(
            d['headline']==q['headline'] and d['summary']==q['summary'] for q in decisions)]
        if legacy:
            disposition={'state':'waiting','reason':'Awaiting the saved client decision.',
                'wake_on':'A response to the saved client question.',
                'wait_for':[{'kind':'human_response','id':d['id']} for d in legacy],
                'references':[],'goal_ids':[]}
    if disposition is not None:
        from .project_wait_review import requires_review, verified_review
        if native and job.get('runtime_instance') and requires_review(disposition):
            verified_review(job,disposition)
        if native:
            disposition=bind_submitted_request(disposition,issued)
            from .assignment_waits import bind_submitted_owner_waits
            disposition=bind_submitted_owner_waits(state,disposition,job['id'])
        validate_disposition(state,disposition,result,enforce_work_rules=native)
        from .requirement_amendments import token
        state['coordination_disposition']={**deepcopy(disposition),'job_id':job['id'],'at':now(),
            'framework_revision':state['framework']['revision'],
            'requirement_tokens':{r['id']:token(r) for r in state['requirements']}}
    for notice in state.get('communication_alerts',{}).values():
        if notice['status']=='open' and any(d['id']==notice.get('request_id') and d['status']=='answered' for d in state['decisions']):
            notice.update(status='resolved',resolved_at=now(),resolved_by=job['id'])
    if state.get('app_version')==3 and not batch and job.get('trigger')=='coordination_recovery' and (disposition or result.get('assignments')):
        source=job.get('parent')
        for notice in state.get('communication_alerts',{}).values():
            if notice['id'].endswith(str(source)):
                notice.update(status='resolved',resolved_at=now(),resolved_by=job['id'])
    unresolved=[]
    for m in messages:
        original=next((j for j in state['jobs'] if j['id']==m['task_id']),{})
        # Successful named checkpoints retain their more specific guarded review path.
        if original.get('completion_handoff'):continue
        row=state.get('outcomes',{}).get(m.get('outcome_key'),{})
        legacy_closed=('coordination_disposition' not in result and m['terminal_state']=='complete' and row.get('status')=='complete')
        resource=state.get('effort_requests',{}).get(m['task_id'],{})
        resource_disposed=resource.get('decided_by')==job['id'] and resource.get('status')!='pending'
        issue=(original.get('completion_result') or {}).get('coordination_issue') or {}
        question_addresses_return=(m['outcome_key'],issue.get('activity_key')) in request_activities
        if (disposition or resource_disposed or m['outcome_key'] in changed|assigned|requests
                or question_addresses_return or (decisions and not native_questions) or legacy_closed):
            m.update(status='assessed',assessed_by=job['id'],assessed_at=now(),
                disposition=disposition['reason'] if disposition else resource['reason'] if resource_disposed else 'Affected work has a recorded plan, assignment or human request.')
        else:unresolved.append(m)
    # Native v2 responses must explicitly own the project's next disposition when idle.
    native_contract='coordination_disposition' in result
    owned_review=state.get('app_version')==3 and (
        any(j['id']!=job['id'] and j.get('channel')=='orchestrator' and j['status'] in {'queued','running','held'}
            and (j.get('review_for') or j.get('return_message_ids')) for j in state['jobs'])
        or any(d['status']=='pending' and (d.get('review_for') or d.get('return_message_ids')) for d in state.get('outcome_outbox',[])))
    moving=bool(owned_review or result.get('assignments') or any(j.get('outcome_key') and j['status'] in {'queued','running','held','stopping'} for j in state['jobs'])
        or any(d['status']=='pending' and d.get('outcome_key') for d in state.get('outcome_outbox',[])))
    # A direct, scope-only maintenance request ends when its accounts are reconciled.
    # It does not take over the project's next execution decision. Returns and
    # checkpoint/recovery turns still require their normal disposition.
    maintenance_only=bool(state.get('app_version')==3 and job.get('trigger')=='chat'
        and not job.get('review_for') and not job.get('return_message_ids')
        and result.get('v3_effort_scope_reconciliations')
        and all(not value for key,value in result.items() if key not in
                {'status','headline','summary','detail','v3_effort_scope_reconciliations'}))
    gap=bool(unresolved) or (native_contract and not disposition and not moving and not maintenance_only and not issued)
    if batch:
        from .coordination_batch import finish as finish_batch
        gap=bool(unresolved or not (disposition or result.get('assignments') or result.get('external_owner_assignments')))
        finish_batch(state,job,gap=gap)
    if not gap:
        if issued and all(not value for key,value in result.items()
                          if key not in {'status','headline','summary','detail','decisions'}):
            job['local_client_questions_only']=True
        if state.get('app_version')==3 and disposition and not batch:
            # A later valid project disposition owns the next action. Close only
            # prior completed coordinator gaps, not failures, custody notices or
            # an unresolved return. Intake itself never clears these notices.
            prior=set()
            for source in state['jobs']:
                if source['id']==job['id']:break
                if source.get('channel')=='orchestrator' and source['status']=='complete' and not source.get('execution_unsettled'):
                    prior.add('gap:'+source['id'])
            for notice in state.get('communication_alerts',{}).values():
                if notice['status']=='open' and notice['id'] in prior:
                    notice.update(status='resolved',resolved_at=now(),resolved_by=job['id'],
                        resolution='Superseded by the current validated project disposition.')
        covered=set(job.get('context_failure_ids',[]))
        for notice in state.get('communication_alerts',{}).values():
            if notice['status']=='open' and notice.get('context_failure_task_id') in covered:
                notice.update(status='resolved',resolved_at=now(),resolved_by=job['id'])
        return
    reason='The coordination turn ended without an owned next action or explicit project disposition.'
    if job.get('trigger') in {'communication_repair','execution_reconciliation','coordination_recovery','action_reconciliation','bounded_round'}:
        attention(state,'gap:'+job['id'],reason)
        for m in unresolved:m.update(status='needs_attention',error=reason)
    else:
        from .outcomes import stage
        d=stage(state,reason+' Review current project goals and saved returns. Assign useful authorized work, '
            'raise the actual human decision, or record coordination_disposition with a concrete wake-up condition. '
            'This is one bounded coordination repair, not permission to retry owner operations.',
            identity='communication-repair-'+job['id'],trigger='communication_repair',parent=job['id'])
        for m in unresolved:m['review_delivery_id']=d['id']
        job['communication_repair_id']=d['id']


def validate_disposition(state,value,result,*,enforce_work_rules=False):
    from .reviews import validate_references
    fields={'state','reason','wake_on','wait_for','references','goal_ids'}
    optional={'economic_stop'} if state.get('app_version')==3 else set()
    if not isinstance(value,dict) or not fields<=set(value) or set(value)-fields-optional:
        raise ValueError('A project disposition needs state, reason, wake_on, wait_for, references and goal_ids.')
    if value['state'] not in {'working','waiting','deferred','complete'}:raise ValueError('Invalid coordination disposition.')
    text(value['reason'],'Project next disposition',6000);validate_references(value['references'])
    if not isinstance(value['wake_on'],str) or len(value['wake_on'])>2000:raise ValueError('Invalid wake-up condition.')
    from .framework import working_baseline
    framework=working_baseline(state) or state['framework']
    goals={g['id'] for g in framework['content'].get('goals',[])}
    if not isinstance(value['goal_ids'],list) or any(g not in goals for g in value['goal_ids']):raise ValueError('Reference existing framework goals.')
    if value['state'] in {'waiting','deferred'} and not value['wake_on'].strip():raise ValueError('Waiting or deferral needs a concrete wake-up condition.')
    waits=value['wait_for']
    if not isinstance(waits,list) or len(waits)>16:raise ValueError('Invalid named wake-up records.')
    for w in waits:
        if not isinstance(w,dict) or set(w)!={'kind','id'}:raise ValueError('A wake-up record needs kind and id.')
        if w['kind']=='owner_return':
            from .assignment_waits import active_return
            available=active_return(state,w['id'])
        elif w['kind']=='external_return':
            available=any(j['task_id']==w['id'] and j['status'] in {'awaiting_receipt','received','running','blocked','needs_input'} for j in state.get('external_owner_jobs',{}).values())
            if not available:
                from .workshop_waits import outstanding
                available=outstanding(state,w['id'])
        elif w['kind']=='human_response':
            request=next((d for d in state['decisions'] if d['id']==w['id'] and d['status']=='pending'),None)
            if request and state.get('app_version')==3 and activity_scoped_request(state,request):
                raise ValueError('An activity-scoped client question cannot be a project wait.')
            available=request is not None
        else:available=False
        if not available:raise ValueError('A wait must name an outstanding owner assignment, project-matching workshop request or human request, not a completed or missing item.')
    if value['state']=='waiting' and not waits:raise ValueError('Waiting needs an actual outstanding wake-up record.')
    if (enforce_work_rules and value['state'] in {'waiting','deferred'} and waits
            and all(w['kind']=='human_response' for w in waits)
            and (result.get('assignments') or result.get('external_owner_assignments'))):
        raise ValueError('A project-wide client wait requires independent authorized work to have stopped. Save the question and dispatch the independent work.')
    if state.get('app_version')==3:
        validate_deferral(state,value,require_owned_wait=enforce_work_rules and bool(goals))
    if value['state']=='complete' and (not working_baseline(state) or not goals or set(value['goal_ids'])!=goals or not value['references']):
        raise ValueError('Project completion needs evidence covering the current project goals.')
    if value['state']=='working' and not (result.get('assignments') or any(j.get('outcome_key') and j['status'] in {'queued','running','stopping'} for j in state['jobs'])
            or any(j['status'] in {'received','running'} for j in state.get('external_owner_jobs',{}).values())):
        raise ValueError('Working needs an actual local assignment or received external-owner assignment.')


def validate_deferral(state,value,*,require_owned_wait=False):
    """Dependencies are recorded waits; an economic stop is the team's explicit judgment."""
    economic=value.get('economic_stop')
    if economic is not None:
        if (value['state']!='deferred' or not isinstance(economic,dict)
                or set(economic)!={'independent_work_considered','why_not_worthwhile'}):
            raise ValueError('An economic stop belongs only to a deferred project and needs independent work considered and its value judgment.')
        text(economic['independent_work_considered'],'Independent authorized work considered',6000)
        text(economic['why_not_worthwhile'],'Why further authorized work is not worthwhile',6000)
        if not value.get('references'):
            raise ValueError('An economic stop needs saved evidence; it is not a generic permission gate.')
        from .ownership import evidence
        evidence(state,value['references'],None)
    if (value['state']!='deferred' or value.get('wait_for')
            or state.get('project_control',{}).get('last_action') in {'pause','stop'}):
        return
    if require_owned_wait:
        raise ValueError('Deferring the project passively is a no go. Assign useful work, name a real outstanding '
            'dependency, or use ask_client to bring a proposed change or focused discussion question to the client.')
    if economic is None:
        raise ValueError('Do not defer on generic permission to continue. Assign useful already-authorized work, '
            'name a real outstanding wait_for request/dependency, or record an evidence-backed economic_stop. '
            'Keep genuine authority gates specific to the affected activity.')


def external_assignment(state,data,project):
    from .platform_handoffs import REMOTE_TASK
    if data.get('task_id')==REMOTE_TASK:
        from .connector_submission import validate_registration
        validate_registration(state,data)
    from .outcomes import get,can_run
    from .ownership import boundary
    from .requirement_amendments import bindings
    from .reviews import validate_references
    key=text(data.get('task_id'),'External assignment ID',160);row=get(state,data.get('outcome_key'))
    can_run(state,row)
    if data.get('expected_scope_revision')!=row['scope_revision']:raise ValueError('External assignment scope changed.')
    instructions=text(data.get('instructions'),'External assignment context',24000)
    owner=text(data.get('owner'),'External owner',160)
    refs=deepcopy(data.get('references',[]));validate_references(refs)
    versions=reference_versions(state,refs,project)
    limit=data.get('effort_limit_seconds',0)
    if type(limit) is not int or not 1<=limit<=10800:raise ValueError('Declare the external assignment effort allowance in seconds.')
    body={'task_id':key,'outcome_key':row['key'],'owner':owner,'instructions':instructions,'references':refs,
        'effort_limit_seconds':limit,'scope_revision':row['scope_revision'],'assigned_boundary':boundary(row),'reference_versions':versions,
        'framework_revision':state['framework']['revision'],'requirement_tokens':bindings(state,row)}
    token=digest(body);catalog=state.setdefault('external_owner_jobs',{})
    if key in catalog:
        if catalog[key]['assignment_token']!=token:raise ValueError('This external assignment ID already has different instructions.')
        return catalog[key]
    catalog[key]={**body,'assignment_token':token,'status':'awaiting_receipt','created_at':now(),
        'receipt_timeout_seconds':120,'return_timeout_seconds':limit+300,'events':{}}
    return catalog[key]


def reference_versions(state,refs,project):
    versions=[]
    for r in refs:
        if r['kind']=='artifact':
            from .workspace import safe_file
            from ..blender_packages import validate_reference
            h=hashlib.sha256()
            path=safe_file(project,r['target'])
            validate_reference(project,path)
            with path.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
            versions.append(h.hexdigest())
        elif r['kind']=='document':
            from .documents import resolve
            versions.append(digest(resolve(state,r['target'])))
        else:versions.append(digest(r))
    return versions


def external_event(state,data,project=None):
    catalog=state.get('external_owner_jobs',{});job=catalog.get(data.get('task_id'))
    if not job or data.get('assignment_token')!=job['assignment_token']:raise ValueError('Use the exact registered external assignment and context token.')
    identity=text(data.get('event_id'),'External event ID',160);signature=digest(data)
    previous=job['events'].get(identity)
    if previous:
        if previous['signature']!=signature:raise ValueError('This external event ID was used with different contents.')
        return previous
    kind=data.get('state')
    if kind not in {'received','running','complete','failed','interrupted','rejected','blocked','needs_input','status_unknown'}:raise ValueError('Invalid external-owner receipt or return.')
    if job['status'] in TERMINAL-{'status_unknown'}:raise ValueError('This external assignment already ended; do not replay it.')
    if kind in {'running','complete'} and not job.get('received_at'):raise ValueError('The owner must acknowledge the exact assignment before starting or completing it.')
    summary=text(data.get('summary'),'External receipt/result',6000)
    if kind=='received':
        from .requirement_amendments import check_bindings
        try:
            if state['framework']['revision']!=job['framework_revision'] or state['outcomes'][job['outcome_key']]['scope_revision']!=job['scope_revision']:
                raise ValueError('The assignment scope changed before the receipt arrived.')
            check_bindings(state,job['requirement_tokens'])
            if project is not None and reference_versions(state,job['references'],project)!=job['reference_versions']:
                raise ValueError('An assigned source changed before the receipt arrived.')
        except ValueError as exc:kind='rejected';summary='Application rejected the stale assignment context: '+str(exc)
    refs=deepcopy(data.get('references',[]))
    from .reviews import validate_references
    validate_references(refs)
    if project is not None:
        from .requirement_amendments import references
        references(state,refs,project)
    receipt={'id':identity,'state':kind,'summary':summary,'references':refs,'signature':signature,'at':now()}
    job['events'][identity]=receipt;job.update(status=kind,updated_at=now())
    if kind=='received':job['received_at']=now()
    if kind!='status_unknown':
        for message in inbox(state).values():
            if (message.get('external') and message['task_id']==job['task_id']
                    and message['terminal_state']=='status_unknown' and message['status'] in {'pending','needs_attention'}):
                message.update(status='superseded',superseded_by=identity,disposition='A later exact-context receipt or return resolved the unknown delivery state.')
    if kind in TERMINAL|{'blocked','needs_input'}:
        publish(state,'external:'+job['task_id']+':'+identity,task_id=job['task_id'],outcome_key=job['outcome_key'],
            owner=job['owner'],terminal_state=kind,summary=summary,references=refs,external=True,
            framework_revision=job['framework_revision'],scope_revision=job['scope_revision'])
    return receipt


def status(state):
    if state.get('app_version')==3 and state.get('v3_recovery',{}).get('status') in {'checking_custody','custody_unknown'}:
        return {'state':'waiting','label':'Reconciling interrupted execution',
            'detail':'Saved work is held while the app checks whether its prior processes have exited. Coordination resumes autonomously after custody is established. Project Guide remains available.'}
    if state.get('communication_control',{}).get('resume_required'):
        return {'state':'coordination_needed','label':'Resume project coordination',
                'detail':'Local sessions were interrupted. Saved work is preserved; reconcile external-owner status before resuming.'}
    notices=[n for n in state.get('communication_alerts',{}).values() if n['status']=='open']
    if notices:
        cause=next((j for j in state['jobs'] if notices[-1]['id'].endswith(j['id'])),{})
        if cause.get('review_for') or cause.get('trigger')=='execution_reconciliation':return None
    if notices:return {'state':'coordination_needed','label':'Project coordination needs attention','detail':notices[-1]['reason']}
    disposition=state.get('coordination_disposition')
    latest=next((j for j in reversed(state.get('jobs',[])) if not j.get('local_client_questions_only')), {})
    from .requirement_amendments import token
    if (disposition and disposition.get('job_id')==latest.get('id') and disposition.get('framework_revision')==state['framework']['revision']
            and disposition.get('requirement_tokens')=={r['id']:token(r) for r in state['requirements']}):
        if state.get('app_version')==3 and disposition['state'] in {'waiting','deferred'}:
            from .workshop_waits import WorkshopWaitUnavailable,WorkshopReturnReady
            try:
                validate_disposition(state,{k:v for k,v in disposition.items() if k in
                    {'state','reason','wake_on','wait_for','references','goal_ids','economic_stop'}},{'assignments':[]})
            except WorkshopWaitUnavailable as exc:
                return {'state':'waiting','label':'Workshop status temporarily unavailable','detail':str(exc)}
            except WorkshopReturnReady as exc:
                return {'state':'review','label':'Workshop response needs assessment','detail':str(exc)}
            except (ValueError,KeyError) as exc:
                return {'state':'coordination_needed','label':'Project next action needs correction','detail':str(exc)}
        labels={'working':('active','Work assigned'),'waiting':('waiting','Waiting on the named next action'),
                'deferred':('deferred','Project deferred'),'complete':('complete','Project goals assessed complete')}
        status,label=labels[disposition['state']]
        if disposition['state']=='waiting' and disposition['wait_for'] and all(w['kind']=='human_response' for w in disposition['wait_for']):
            label='Waiting for your decision'
        return {'state':status,'label':label,'detail':disposition['reason']+(' Wake-up: '+disposition['wake_on'] if disposition.get('wake_on') else '')}
    return None


def overdue_jobs(state):
    moment=datetime.now(timezone.utc)
    for j in state.get('external_owner_jobs',{}).values():
        if j['status'] not in {'awaiting_receipt','received','running'}:continue
        at=datetime.fromisoformat(j.get('received_at') or j['created_at'])
        limit=j['receipt_timeout_seconds'] if j['status']=='awaiting_receipt' else j['return_timeout_seconds']
        if (moment-at).total_seconds()>=limit:yield j


def check_deadlines(state):
    for j in overdue_jobs(state):
        prior=j['status'];j.update(status='status_unknown',updated_at=now())
        publish(state,'external:'+j['task_id']+':overdue-'+digest([prior,j.get('received_at')])[:12],task_id=j['task_id'],outcome_key=j['outcome_key'],owner=j['owner'],
            terminal_state='status_unknown',summary='External '+('assignment receipt' if prior=='awaiting_receipt' else 'return')+
            ' is overdue. Reconcile with the same owner; remote execution may still be active. Do not resend or replay operations.',external=True)


def context(state,job=None):
    messages=list(state.get('owner_returns',{}).values())
    pending=[m for m in messages if m['status'] in {'pending','needs_attention'}]
    recorded=[m for m in messages if m['status']=='recorded']
    if job and 'coordination_return_ids' in job:
        links=set(job['coordination_return_ids'])
        returns=[m for m in pending if m['id'] in links]
        separate={'separate_checkpoints':[{k:m.get(k) for k in ('task_id','outcome_key','review_delivery_id')}
            for m in pending if m['id'] not in links and (m.get('review_delivery_id') or '').startswith('checkpoint-')][:20]}
    else:
        returns=(pending[:20]+recorded[-max(0,20-len(pending)):])[:20]
        separate={}
    return {'owner_returns':deepcopy(returns), **separate,
        'external_owners':[{k:j.get(k) for k in ('task_id','outcome_key','owner','status','assignment_token','scope_revision','effort_limit_seconds')}
                           for j in state.get('external_owner_jobs',{}).values() if j['status'] not in TERMINAL-{'status_unknown'}][-20:],
        'project_disposition':state.get('coordination_disposition'),
        'resume_required':state.get('communication_control',{}).get('resume_required',False)}
