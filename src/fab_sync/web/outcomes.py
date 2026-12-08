"""Outcome ownership layered onto the established FabSync project records."""
from copy import deepcopy
import hashlib
import json
import re

from .workspace import event, identifier, now, text
from .reviews import validate_references


def get(state,key):
    row=state.get('outcomes',{}).get(key)
    if row is None:raise ValueError('Choose an existing outcome.')
    return row


def key(value):
    from .contracts import identifier
    return identifier(value)


def planning_goals(state):
    """Known intended goals, including a current proposal, are valid planning links."""
    goals={g['id'] for g in state['framework']['content']['goals']}
    from .framework import working_baseline
    baseline=working_baseline(state)
    if baseline:goals.update(g['id'] for g in baseline['content']['goals'])
    proposal=state['framework'].get('proposal')
    if proposal and proposal.get('based_on_revision')==state['framework']['revision']:
        goals.update(g['id'] for g in proposal['content']['goals'])
    return goals


def scope_fields(data,state):
    if {'component','department','channel','primary_discipline'} & set(data):
        raise ValueError('Outcome owners have no department or primary discipline. Use optional tags for discovery.')
    goal_ids=data.get('goal_ids',[]);requirement_ids=data.get('requirement_ids',[])
    goals=planning_goals(state);requirements={r['id'] for r in state['requirements']}
    for name,values,allowed in [('goals',goal_ids,goals),('requirements',requirement_ids,requirements)]:
        if not isinstance(values,list) or len(values)>30 or any(v not in allowed for v in values):raise ValueError('Link existing project '+name+'.')
    tags=data.get('tags',[])
    if not isinstance(tags,list) or len(tags)>12:raise ValueError('Use at most 12 optional tags.')
    kind=data.get('work_kind','delivery')
    if kind not in {'exploration','delivery'}:raise ValueError('Choose bounded exploration or delivery under agreed requirements.')
    return {'title':text(data.get('title'),'Outcome title',200),'purpose':text(data.get('purpose'),'Purpose',6000),
        'success_criteria':text(data.get('success_criteria'),'Expected result and checks',6000),
        'owner':text(data.get('owner','Outcome owner'),'Owner label',120),'tags':[text(v,'Tag',60) for v in tags],
        'goal_ids':list(dict.fromkeys(goal_ids)),'requirement_ids':list(dict.fromkeys(requirement_ids)),
        'work_kind':kind,
        'constraints':text(data['constraints'],'Constraints',6000) if data.get('constraints') else '',
        'interfaces':text(data['interfaces'],'Interfaces',6000) if data.get('interfaces') else ''}


def create(state,data,*,actor='Human'):
    identity=key(data.get('key') or identifier())
    if identity in state.setdefault('outcomes',{}):raise ValueError('That outcome already exists.')
    row={'key':identity,**scope_fields(data,state),'scope_revision':1,'created_at':now(),'updated_at':now(),
        'status':'ready','exists':'','changed':'','uncertainties':[],'next_step':data.get('next_step',''),
        'references':[],'history':[],'assessments':[],'session_id':None,
        'assigner':'human' if actor=='Human' else 'orchestrator'}
    state['outcomes'][identity]=row
    event(state,'orchestrator','Outcome established',row['title']+' · '+actor)
    return row


def edit(state,data,*,actor='Human'):
    row=get(state,data.get('key'))
    if data.get('expected_revision')!=row['scope_revision']:raise ValueError('The outcome changed. Review its current scope; your draft is kept.')
    proposed=scope_fields({**row,**data},state)
    if proposed=={k:row.get(k,'') for k in proposed}:return row
    from .ownership import boundary
    if boundary(proposed)==boundary(row):
        row['tags']=deepcopy(proposed['tags'])
        event(state,'orchestrator','Outcome filters updated',row['title'])
        return row
    row['history'].append({k:deepcopy(v) for k,v in row.items() if k not in {'history','assessments'}})
    row.update(proposed,scope_revision=row['scope_revision']+1,updated_at=now(),status='ready')
    if actor=='Human':row['assigner']='human'
    row.pop('goal_attainment',None)
    # Earlier workflow evidence is retained, but is not a plan for the new goal.
    if row.get('workflow'):
        row.setdefault('workflow_history',[]).append(deepcopy(row.pop('workflow')))
    event(state,'orchestrator','Outcome scope updated',row['title']+'. Existing outputs remain; assess them against the revised intended result.')
    return row


def sync_plan(state,job,keys=None):
    """Plans describe dependencies; owners keep the current explanation and evidence."""
    for work in state.get('coordination_plan',{}).get('workstreams',[]):
        if keys is not None and work['key'] not in keys:continue
        identity=work['key'];row=state.setdefault('outcomes',{}).get(identity)
        if not row:
            row=create(state,{'key':identity,'title':work['title'],'purpose':work['reason'],
                'success_criteria':work.get('success_criteria') or work['next_step'],
                'owner':work.get('owner') or work['title']+' owner',
                'tags':work.get('tags',[]),'goal_ids':work.get('goal_ids',[]),
                'requirement_ids':work.get('requirement_ids',[]),'work_kind':work.get('work_kind','delivery'),
                'next_step':work['next_step'],'constraints':work.get('constraints',''),
                'interfaces':work.get('interfaces','')},actor='Orchestrator')
            row['status']=work['status']
        else:
            from .ownership import BOUNDARY_FIELDS
            for field in BOUNDARY_FIELDS:
                if field!='purpose' and field in work and work[field]!=row.get(field,''):
                    raise ValueError('The assigned outcome boundary is stable. Use an evidenced goal-amendment proposal and assigner review to change '+field+'. Record intermediate steps in the owner workflow.')
            if work.get('expected_scope_revision',row['scope_revision'])!=row['scope_revision']:
                raise ValueError('The outcome changed; review its current assigned boundary.')
            if 'tags' in work:row['tags']=deepcopy(work['tags'])
        if not row['assessments'] or row['updated_at']<=job.get('started_at',now()):
            # A newer owner report wins over an older coordination snapshot.
            row['status']=work['status'];row['next_step']=work['next_step']
        row['prerequisite_keys']=work['prerequisite_keys']
        if work['status']=='complete' and row.get('goal_attainment')=='progress':
            raise ValueError('A completed work step does not complete the assigned goal. Retain the outcome until its goal is achieved.')


def can_run(state,row):
    from .framework import working_baseline
    baseline=working_baseline(state)
    if any(g not in planning_goals(state) for g in row['goal_ids']):
        raise ValueError('This outcome links goals that are no longer in the current framework or proposal. Review its scope before continuing.')
    plan=state.get('coordination_plan',{})
    from .coordination import missing_inputs
    missing=missing_inputs(state,row['key'])
    if missing:raise ValueError('This outcome waits for: '+'; '.join(p['title'] for p in missing))
    from .delegation import missing as dependency_inputs
    needed=dependency_inputs(state,row['key'])
    if needed:raise ValueError('This outcome needs the agreed input: '+'; '.join(d['required_output'] for d in needed))
    if row['work_kind']=='exploration':return
    if not baseline:raise ValueError('Agree the project framework before dependent delivery work. Bounded exploration may resolve a named open question first.')
    if any(g not in {v['id'] for v in baseline['content']['goals']} for g in row['goal_ids']):
        raise ValueError('This outcome depends on goals in a framework draft that has not yet been agreed.')
    required=row['requirement_ids']
    if not required or any(next(r for r in state['requirements'] if r['id']==identity)['status']!='accepted' for identity in required):
        raise ValueError('This delivery outcome needs a human-accepted working requirements baseline for its affected scope. Prepare or link that baseline first.')


def snapshot(state):
    rows=deepcopy(list(state.get('outcomes',{}).values()))
    for row in rows:
        from .completion import view as completion_view
        row['completion_review']=completion_view(state,row)
        if row['completion_review']:row['status']='review'
        jobs=[j for j in state['jobs'] if j.get('outcome_key')==row['key']]
        row['jobs']=[j['id'] for j in jobs]
        row['live_tasks']=[{'id':j['id'],'status':j['status'],'model':j.get('model','')} for j in jobs if j['status'] in {'queued','running','held','stopping'}]
        from .ownership import boundary, runnable
        row['assigned_boundary']=boundary(row)
        row['runnable_activities']=[a['key'] for a in runnable(row,state)]
        row['amendment_proposals']=[deepcopy(p) for p in state.get('outcome_amendments',{}).values() if p['outcome_key']==row['key']]
        try:can_run(state,row);row['scope_ready']=True;row['scope_note']=''
        except ValueError as exc:row['scope_ready']=False;row['scope_note']=str(exc)
        prerequisites=[p for p in state.get('coordination_plan',{}).get('prerequisites',[])
            if p['key'] in row.get('prerequisite_keys',[]) and p['status']=='open']
        submitted={d['id'] for d in state.get('decisions',[]) if d.get('request_state')=='submitted'
            and any(p.get('decision_id')==d['id'] for p in prerequisites)}
        related=set();assessment=None
        for job in state['jobs']:
            if job['channel']!='orchestrator':continue
            if any(identity in job.get('prompt','') for identity in submitted) or job.get('resumes_job_id') in related:
                related.add(job['id']);assessment=job
        if submitted:
            note='Your response is saved and awaits team assessment.'
            if assessment:
                row['assessment_job_id']=assessment['id']
                if assessment['status'] in {'queued','running','held'}:
                    note='Your response is saved. Its orchestrator assessment is '+assessment['status']+'.'
                elif assessment['status']=='failed':
                    note='Your response is saved, but its orchestrator assessment failed. Review the assessment task to recover saved work.'
            row['scope_note']=note+' '+row['scope_note']
    return rows


def report(state,result,job,project=None):
    live_row=get(state,job['outcome_key']);row=deepcopy(live_row);data=result.get('outcome_update')
    if not isinstance(data,dict):raise ValueError('An outcome owner must return its current explanation.')
    if job.get('outcome_scope_revision')!=row['scope_revision']:
        raise ValueError('The outcome scope changed during this task. Saved outputs need assessment against the current scope.')
    can_run(state,row)
    refs=data.get('references',[]);validate_references(refs)
    for ref in refs:
        try:
            if ref['kind']=='artifact' and project is not None:
                from .workspace import safe_file
                safe_file(project,ref['target'])
            elif ref['kind']=='document':
                from .documents import resolve
                resolve(state,ref['target'])
            elif ref['kind'] in {'requirement','decision'} and not any(r['id']==ref['target'] for r in state[ref['kind']+'s']):
                raise ValueError('Record not found')
            elif ref['kind']=='external' and ref['target'] not in state.get('external_records',{}):raise ValueError('Exchange not found')
        except (ValueError,OSError,KeyError):raise ValueError('Saved outcome evidence is unavailable: '+ref['target']) from None
    uncertainties=data.get('uncertainties',[])
    if not isinstance(uncertainties,list) or len(uncertainties)>16:raise ValueError('Use at most 16 concrete uncertainties.')
    update={k:text(data.get(k,''),k,6000) if data.get(k) else '' for k in ('exists','changed','next_step')}
    update['uncertainties']=[text(v,'Uncertainty',2000) for v in uncertainties]
    attainment=data.get('goal_attainment',row.get('goal_attainment'))
    if attainment is not None and attainment not in {'progress','achieved','unachievable'}:
        raise ValueError('Distinguish goal progress, achievement and an evidenced infeasibility conclusion.')
    from .completion import bounded_contribution
    bounded=bounded_contribution(job)
    if bounded and data.get('goal_attainment')!='progress':
        raise ValueError('This assignment is a bounded contribution. Use goal_attainment=progress for the standing outcome '
                         'and status=complete when the contribution is finished. Cite the saved result.')
    if result.get('workflow_update') is not None:
        from .ownership import workflow
        if attainment is None:raise ValueError('An owner workflow needs an explicit goal-attainment assessment.')
        workflow(state,row,result['workflow_update'],job,project)
    if bounded:
        if result['status']=='complete' and not result.get('continue_work'):
            from .ownership import evidence
            evidence(state,refs,project)
        # The task result is saved on its job. Owner workflow edits can still
        # apply, without replacing the standing outcome's assessment or status.
        live_row.clear();live_row.update(row)
        return live_row
    if attainment=='achieved':
        from .ownership import evidence
        evidence(state,refs,project)
        from .coordination import missing_inputs
        if missing_inputs(state,row['key'],all_activities=True):
            raise ValueError('The standing outcome has open activity prerequisites. Use goal_attainment=progress when '
                             'only the current task or milestone is complete.')
        from .delegation import plan, current
        if any(d['consumer']==row['key'] and d['status']!='superseded' and (d['status']!='satisfied' or not current(state,d)) for d in plan(state)['dependencies'].values()):
            raise ValueError('Accept the precise dependency inputs before claiming the assigned goal achieved.')
        if any(a['status']!='complete' for a in row.get('workflow',{}).get('activities',[])):
            raise ValueError('Finish or explicitly revise the remaining workflow before claiming the assigned goal achieved.')
    if attainment=='unachievable' and not result.get('outcome_amendments'):
        raise ValueError('Support an infeasibility conclusion with the exhausted alternatives in a goal-amendment proposal.')
    if attainment is not None:update['goal_attainment']=attainment
    row['assessments'].append({'at':now(),'job_id':job['id'],'summary':result['summary'],'detail':result['detail'],**deepcopy(update),'references':deepcopy(refs)})
    row.update(update,references=deepcopy(refs),updated_at=now(),status={'active':'ready','needs_input':'waiting','blocked':'blocked','complete':'complete'}[result['status']])
    if attainment is not None:
        from .ownership import runnable
        row['status']='complete' if attainment=='achieved' else ('ready' if runnable(row,state) else 'blocked' if attainment=='unachievable' else 'waiting' if result['status']=='needs_input' else 'ready')
    if result.get('continue_work') and row['status']=='ready':row['status']='active'
    live_row.clear();live_row.update(row)
    return live_row


def stage(state,prompt,*,outcome_key=None,model='',model_reason='',parent=None,trigger='outcome_followup',identity=None,
          on_completion=None,expected_scope_revision=None):
    identity=identity or identifier()
    if state.get('app_version')==3:
        from .v3_policy import continuation_gate
        outcome_key,identity,prompt,trigger=continuation_gate(state,outcome_key,parent,identity,prompt,trigger)
        if trigger=='stalled_owner':
            expected_scope_revision=None
            on_completion=None
    old=next((d for d in state.setdefault('outcome_outbox',[]) if d['id']==identity),None)
    if old:return old
    row={'id':identity,'prompt':prompt,'outcome_key':outcome_key,'model':model,'model_reason':model_reason,
         'parent':parent,'trigger':trigger,'status':'pending','at':now(),'error':''}
    if on_completion is not None:row['on_completion']=deepcopy(on_completion)
    if expected_scope_revision is not None:row['expected_scope_revision']=expected_scope_revision
    state['outcome_outbox'].append(row);return row


def issue_key(identity,issue):
    return hashlib.sha256(json.dumps([identity,issue],sort_keys=True).encode()).hexdigest()[:24]
