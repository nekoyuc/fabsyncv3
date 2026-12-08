"""Application-enforced completion handoffs; independent of product requirements."""
import json
from copy import deepcopy

from .workspace import event, now, text


LIVE = {'queued', 'running', 'held', 'stopping'}
OUTCOME_REVIEW_REASON = 'Review the achieved outcome against the assigned success criteria.'


def bounded_contribution(job):
    return job.get('completion_scope') == 'bounded_contribution'


def policy(value=None):
    if value is None:return {'action':'record_only','reason':''}
    if not isinstance(value,dict) or set(value)-{'action','reason','boundary'} or not {'action','reason'}<=set(value):
        raise ValueError('Completion behavior needs an action and reason.')
    if value['action'] not in {'record_only','orchestrator_review'} or not isinstance(value['reason'],str):
        raise ValueError('Choose local completion or a named orchestrator checkpoint.')
    reason=text(value['reason'],'Checkpoint purpose',4000) if value['reason'] else ''
    if value['action']=='orchestrator_review' and not reason:
        raise ValueError('An orchestrator checkpoint needs a specific purpose.')
    result={'action':value['action'],'reason':reason}
    if 'boundary' in value:
        boundary=value['boundary']
        if boundary not in {'local_result','outcome_acceptance','shared_boundary','authority_change'}:
            raise ValueError('Name a consequential completion boundary.')
        if value['action']=='orchestrator_review' and boundary=='local_result':
            raise ValueError('Routine local results do not require an orchestrator approval gate.')
        result['boundary']=boundary
    return result


def disposition_returns(state, updates, job, project):
    """Close the exact failed-review handoff through a later evidenced judgment."""
    if not isinstance(updates,list) or len(updates)>32:raise ValueError('Use at most 32 exact handoff dispositions.')
    if updates and (job.get('outcome_key') or job['channel']!='orchestrator'):
        raise ValueError('Only the assigner dispositions owner handoffs.')
    from .ownership import evidence
    from .requirement_amendments import changed_since
    for update in updates:
        original=source(state,update.get('task_id'))
        if not original or not original.get('completion_handoff') or original['status']!='complete':
            raise ValueError('Choose a completed owner task with an exact recorded handoff.')
        row=state['outcomes'][original['outcome_key']]
        delivery=next((d for d in state.get('outcome_outbox',[])
                       if d['id']==original['completion_handoff'].get('delivery_id')),None)
        reviewer=source(state,delivery.get('job_id')) if delivery else None
        binding=delivery.get('review_context') if delivery else None
        reassessed=bool(delivery and delivery.get('status')=='delivered'
            and delivery.get('review_for')==original['id'] and isinstance(binding,dict)
            and isinstance(binding.get('assessment_job_id'),str) and binding['assessment_job_id']
            and isinstance(binding.get('requirement_tokens'),dict)
            and set(binding['requirement_tokens'])==set(row['requirement_ids'])
            and reviewer and reviewer.get('channel')=='orchestrator'
            and reviewer.get('review_for')==original['id']
            and reviewer.get('review_context')==binding)
        if (update.get('expected_framework_revision')!=state['framework']['revision']
            or update.get('expected_scope_revision')!=row['scope_revision']):
            raise ValueError('The handoff scope changed; obtain a current-scope assessment.')
        if reassessed:
            # A later assigner may finish an evidenced disposition after the
            # current-bound review's save was blocked. Never revive old guards.
            check_review_context(state,reviewer)
        elif (original.get('outcome_scope_revision')!=row['scope_revision'] or changed_since(state,original)):
            raise ValueError('The handoff scope changed; obtain a current-scope assessment.')
        if not reassessed and row.get('assessments') and row['assessments'][-1]['job_id']!=original['id']:
            raise ValueError('A newer owner result supersedes this handoff.')
        if any(j.get('review_for')==original['id'] and j['id']!=job['id'] and j['status'] in LIVE for j in state['jobs']):
            raise ValueError('This handoff already has an active reviewer.')
        if state.get('app_version')==3:
            from .scope import check
            check(state,binding if reassessed else original,row)
        reason=text(update.get('reason'),'Exact handoff disposition',4000)
        evidence(state,update.get('references',[]),project)
        handoff=original['completion_handoff']
        if handoff['status']=='reviewed':
            if handoff.get('reason')!=reason:raise ValueError('The handoff already has a different disposition.')
            continue
        moving=any(j.get('outcome_key')==row['key'] and j['status'] in LIVE for j in state['jobs']) or any(
            d.get('outcome_key') == row['key'] and d.get('parent') == job['id'] and d['status'] == 'pending'
            and d.get('expected_scope_revision') == row['scope_revision'] for d in state.get('outcome_outbox', []))
        if row['status'] not in {'complete','deferred','blocked','waiting'} and not moving:
            raise ValueError('Record the affected outcome disposition or next assignment before closing its handoff.')
        handoff.update(status='reviewed',reviewed_at=now(),review_job_id=job['id'],reason=reason,
                       disposition=row['status'],next_step=row.get('next_step',''),references=deepcopy(update['references']))
        if reassessed:
            handoff.update(disposition_reassessment_id=delivery['id'],
                           disposition_context=deepcopy(delivery['review_context']))
        message=state.get('owner_returns',{}).get('return:'+original['id'])
        if message:message.update(status='assessed',assessed_by=job['id'],assessed_at=now(),disposition=reason)


def source(state, identity):
    return next((j for j in state['jobs'] if j['id']==identity),None)


def check_review_context(state, job):
    """A queued/recovered review cannot apply a result against a different scope."""
    if not job.get('review_for'):return
    original=source(state,job['review_for'])
    row=state.get('outcomes',{}).get(original.get('outcome_key')) if original else None
    binding=job.get('review_context') or original or {}
    if not row or row['scope_revision']!=binding.get('outcome_scope_revision'):
        raise ValueError('The checkpoint outcome scope changed. Reassess the saved result against the current scope before continuing.')
    if state.get('app_version')==3:
        from .scope import check
        check(state,binding,row)
    elif state['framework']['revision']!=binding.get('framework_revision'):
        raise ValueError('The checkpoint framework changed. Reassess the saved result against the current framework before continuing.')
    if row.get('assessments') and row['assessments'][-1]['job_id']!=binding.get('assessment_job_id',original['id']):
        raise ValueError('A newer owner result superseded this checkpoint. Review the current result before continuing.')
    from .requirement_amendments import check_bindings
    check_bindings(state,binding.get('requirement_tokens'))
    if binding is original:
        from .requirement_amendments import changed_since
        if changed_since(state,original):raise ValueError('The linked requirements changed after this checkpoint. Request a current-scope reassessment.')


def stage_checkpoint(state, job, *, repair=False, error='',review_context=None):
    from .outcomes import stage
    identity=('checkpoint-repair-' if repair else 'checkpoint-')+job['id']
    if review_context:
        from .outcomes import issue_key
        identity+='-'+issue_key(job['id'],review_context)
    row=state['outcomes'][job['outcome_key']]
    result=job.get('completion_result',{})
    reason = job.get('on_completion', {}).get('reason') or OUTCOME_REVIEW_REASON
    context={'task_id':job['id'],'outcome_key':row['key'],
        'framework_revision':job.get('framework_revision'),'scope_revision':job.get('outcome_scope_revision'),
        'checkpoint':reason, 'headline':job.get('headline',''),
        'summary':job.get('summary',''),'next_step':result.get('next_step',''),
        'references':[{'kind':'artifact','target':'artifacts/webui/reports/'+job['id']+'.json',
                       'label':'Completed task report'},*result.get('references',[])],
        'coordination_issue':result.get('coordination_issue')}
    prompt=('Review this completed assignment at its agreed checkpoint. Read its saved result and evidence; '
        'do not repeat completed investigation. Update the affected outcome in coordination_plans: '
        'assign remaining authorized work, explicitly complete or defer its scope with a reason and next '
        'review condition, or link a named prerequisite. Request human judgment only when it is actually '
        'needed. Preserve existing authorization and stop limits. If considering project-wide deferral, apply the '
        'Human-added rules of work to the remaining project goals.\n'
        +json.dumps(context,ensure_ascii=False))
    if repair:prompt+='\nThe previous review left its next action unowned: '+error+' This is one bounded reconciliation; do not create a retry loop.'
    if review_context:prompt+='\nHuman-requested fresh assessment against current context: '+json.dumps(review_context)+'. Read the latest owner result too. Older evidence does not establish completion of revised scope.'
    delivery=stage(state,prompt,parent=job['id'],trigger='checkpoint_reconciliation' if repair else 'completion_checkpoint',identity=identity)
    delivery.update(review_for=job['id'],checkpoint_repair=repair)
    if review_context:delivery['review_context']=dict(review_context)
    job['completion_handoff']={'delivery_id':delivery['id'],'status':'pending','at':now()}
    row['status']='review'
    event(state,'orchestrator','Checkpoint review saved',row['title']+' · '+reason)
    return delivery


def _owned_wait(state,row):
    if state.get('app_version')==3:
        from .peer_dependencies import has_pending_input
        from .workshop_waits import owner_wait_pending
        if owner_wait_pending(state, row) or has_pending_input(state, row):
            return True
        d=state.get('coordination_disposition',{})
        last=next((j for j in reversed(state['jobs']) if j.get('outcome_key')==row['key']
                   and not bounded_contribution(j)),{})
        from .requirement_amendments import token
        if (d.get('state') in {'waiting','deferred'} and d.get('wake_on')
                and set(row.get('goal_ids',[]))<=set(d.get('goal_ids',[]))
                and d.get('framework_revision')==state['framework']['revision']
                and d.get('requirement_tokens')=={r['id']:token(r) for r in state['requirements']}
                and last.get('finished_at','')<=d.get('at','')):
            return True
        from .coordination import missing_inputs
        if any(a['status'] == 'blocked' and a['waiting_for'] and missing_inputs(state, row['key'], a['key'])
                for a in row.get('workflow', {}).get('activities', [])):
            return True
    return (any(p['status']=='pending' and p['outcome_key']==row['key'] for p in state.get('outcome_amendments',{}).values())
        or any(d.get('status')=='pending' and d.get('outcome_key')==row['key'] for d in state.get('decisions',[]))
        or any(p['status']=='open' and p['key'] in row.get('prerequisite_keys',[])
            for p in state.get('coordination_plan',{}).get('prerequisites',[])))


def reconcile(state):
    """Repair recorded handoff obligations, never infer them from report prose."""
    if state.get('is_example') or state.get('project_control',{}).get('last_action')=='stop':return
    for job in state['jobs']:
        result = job.get('completion_result')
        if (job['status']=='complete' and result is not None and not bounded_contribution(job)
                and not job.get('outcome_delivery_error') and not job.get('continuation_delivery_id')
                and not job.get('completion_handoff') and not job.get('effort_review_delivery_id')):
            row = state.get('outcomes', {}).get(job.get('outcome_key'), {})
            achieved = (job.get('owner_milestone') and result.get('goal_attainment') == 'achieved'
                        and row.get('goal_attainment') == 'achieved' and row.get('assessments')
                        and row['assessments'][-1]['job_id'] == job['id'])
            if achieved or job.get('on_completion', {}).get('action') == 'orchestrator_review':
                stage_checkpoint(state, job)
    # A successful local task reporting unfinished work needs an owned next step.
    # Only new-contract tasks participate; historical prose is never reinterpreted.
    gaps=[]
    for row in state.get('outcomes',{}).values():
        if row['status'] not in {'ready','active','waiting','blocked'}:continue
        jobs=[j for j in state['jobs'] if j.get('outcome_key')==row['key']]
        if not jobs or any(j['status'] in LIVE for j in jobs):continue
        job=next((j for j in reversed(jobs) if not bounded_contribution(j)),None)
        if not job:continue
        # Reopening an achieved goal is new work; its earlier result left no unfinished step.
        if (not job.get('execution_contract_version') or job['status']!='complete'
                or not job.get('completion_result') or job.get('outcome_delivery_error')
                or job['completion_result'].get('goal_attainment')=='achieved'
                or job['completion_result'].get('coordination_issue')
                or job.get('completion_handoff') or job.get('continuation_delivery_id') or job.get('execution_reconciliation_id') or job.get('effort_review_delivery_id')
                or job.get('outcome_scope_revision')!=row['scope_revision']):continue
        if any(d['status']=='pending' and d.get('outcome_key')==row['key'] for d in state.get('outcome_outbox',[])):continue
        if _owned_wait(state,row):continue
        gaps.append((row,job))
    if gaps:
        from .outcomes import stage, issue_key
        identities=[j['id'] for r,j in gaps]
        identity='unowned-'+issue_key('execution',identities)
        prompt=('Reconcile these recorded unfinished outcomes whose completed tasks left no assigned next action, '
            'named dependency or human request. Use their saved results. Assign useful work only within existing '
            'authorization, explicitly complete/defer the affected scope, or name the actual dependency. '
            'Do not repeat completed work or retry failed/stopped tasks. This is one bounded reconciliation.\n'
            +json.dumps([{'outcome_key':r['key'],'task_id':j['id'],'next_step':r.get('next_step','')} for r,j in gaps]))
        delivery=stage(state,prompt,identity=identity,trigger='execution_reconciliation',parent=identities[0])
        delivery['reconcile_outcome_keys']=[r['key'] for r,j in gaps]
        for row,job in gaps:job['execution_reconciliation_id']=identity
        event(state,'orchestrator','Unowned next action needs coordination','; '.join(r['title'] for r,j in gaps))


def finish_review(state, result, job):
    if not job.get('review_for'):return
    original=source(state,job['review_for'])
    row=state['outcomes'][original['outcome_key']]
    if any(u.get('task_id')==original['id'] for u in result.get('handoff_dispositions',[])):
        # The explicit v3 disposition is the only writer. Inferring a second
        # disposition from the plan first makes two valid reasons conflict.
        return
    plan=state.get('coordination_plan',{})
    from .coordination import workstream_changes
    changed={w['key'] for w in workstream_changes(result)}
    work=next((w for w in plan.get('workstreams',[]) if w['key']==row['key']),None) if plan.get('job_id')==job['id'] and row['key'] in changed else None
    assigned=any(row['key'] in a.get('workstream_keys',[]) for a in result['assignments'])
    already_owned=any(j.get('outcome_key')==row['key'] and j['status'] in LIVE for j in state['jobs'])
    if work and (work['status'] in {'complete','deferred','blocked'} or assigned or already_owned):
        original['completion_handoff'].update(status='reviewed',reviewed_at=now(),review_job_id=job['id'],
            disposition=work['status'],reason=work['reason'],next_step=work['next_step'])
        return
    error='The checkpoint review needs an explicit disposition in the coordination plan for '+row['title']+'. Ready or active work also needs an assignment.'
    job['checkpoint_review_error']=error
    if not job.get('checkpoint_repair'):
        stage_checkpoint(state,original,repair=True,error=error,review_context=job.get('review_context'))
    else:
        original['completion_handoff'].update(status='needs_attention',error=error,review_job_id=job['id'])
        row['status']='review'
        event(state,'orchestrator','Checkpoint review needs attention',error,'error')


def _delivery_view(state, delivery):
    job=source(state,delivery.get('job_id'))
    seen=set()
    while job and job.get('recovery_job_id') and job['id'] not in seen:
        seen.add(job['id']);job=source(state,job['recovery_job_id']) or job
    status=job['status'] if job else delivery['status']
    error=delivery.get('error','')
    if job and (status in {'failed','interrupted','cancelled'} or job.get('checkpoint_review_error')):
        error=job.get('checkpoint_review_error') or job.get('error') or 'The review task was stopped. Fresh direction is needed.'
    return {'status':status,'job_id':job['id'] if job else None,'error':error}


def view(state, row):
    for proposal in reversed(list(state.get('outcome_amendments',{}).values())):
        if (proposal['outcome_key']==row['key'] and proposal['status']=='pending' and proposal['assigner']=='human'
                and proposal['expected_scope_revision']==row['scope_revision']
                and (not row.get('assessments') or row['assessments'][-1]['job_id']==proposal['assessment_job_id'])):
            return {'status':'waiting','job_id':None,'error':'','label':'Awaiting your goal-amendment review',
                    'owner':'Human assigner','reason':proposal['reason'],'source_job_id':proposal['job_id'],'references':[]}
    assessments = row.get('assessments', [])
    superseded = {assessment['job_id'] for assessment in assessments[:-1]}
    if assessments:
        superseded.discard(assessments[-1]['job_id'])
    for job in reversed(state['jobs']):
        handoff=job.get('completion_handoff')
        if job.get('outcome_key')!=row['key'] or not handoff or handoff['status'] in {'reviewed','cancelled'}:continue
        delivery=next((d for d in state.get('outcome_outbox',[]) if d['id']==handoff['delivery_id']),None)
        current=_delivery_view(state,delivery) if delivery else {'status':'pending','job_id':None,'error':''}
        error=handoff.get('error') or current['error']
        binding = (delivery or {}).get('review_context') or {}
        if (error and current['status'] in {'complete', 'failed', 'interrupted', 'cancelled', 'rejected'}
                and binding.get('assessment_job_id', job['id']) in superseded):
            continue
        label='Checkpoint review needs attention' if error else {'pending':'Review awaiting delivery','queued':'Review queued',
            'running':'Orchestrator reviewing the result','held':'Review held until resume','cancelled':'Checkpoint review cancelled'}.get(current['status'],'Awaiting orchestrator review')
        return {**current,'error':error,'label':label,'owner':'Orchestrator',
                'reason':job.get('on_completion', {}).get('reason') or OUTCOME_REVIEW_REASON,
            'source_job_id':job['id'],'references':[{'kind':'artifact','target':'artifacts/webui/reports/'+job['id']+'.json','label':'Completed task report'}]}
    return None


def summary(state):
    items=[(r,view(state,r)) for r in state.get('outcomes',{}).values()]
    items=[(r,v) for r,v in items if v]
    if items:
        errors=[(r,v) for r,v in items if v['error']]
        humans=all(v['owner']=='Human assigner' for r,v in items)
        mixed=any(v['owner']=='Human assigner' for r,v in items)
        return {'state':'coordination_needed' if errors else 'waiting' if humans else 'review',
            'label':'Checkpoint review needs attention' if errors else 'Waiting for your goal-amendment review' if humans else 'Awaiting assigner reviews' if mixed else 'Awaiting orchestrator review',
            'detail':'; '.join(r['title']+' — '+v['owner']+': '+(v['error'] or v['label']+'. '+v['reason']) for r,v in (errors or items))}
    gaps=[]
    for row in state.get('outcomes',{}).values():
        if row['status'] not in {'ready','active','waiting','blocked'}:continue
        if _owned_wait(state,row):continue
        if any(j.get('outcome_key')==row['key'] and j['status'] in LIVE for j in state['jobs']):continue
        if any(d['status']=='pending' and d.get('outcome_key')==row['key'] for d in state.get('outcome_outbox',[])):continue
        job=next((j for j in reversed(state['jobs']) if j.get('outcome_key')==row['key']
                  and not bounded_contribution(j)),{})
        identity=job.get('execution_reconciliation_id')
        delivery=next((d for d in state.get('outcome_outbox',[]) if d['id']==identity),None)
        if not delivery:continue
        current=_delivery_view(state,delivery)
        if current['status']=='complete':current['error']='The reconciliation finished without assigning or explicitly deferring this next step.'
        gaps.append(row['title']+' — Orchestrator: '+(current['error'] or 'next-action reconciliation '+current['status']))
    if gaps:return {'state':'coordination_needed','label':'Next action needs coordination','detail':'; '.join(gaps)}
    return None
