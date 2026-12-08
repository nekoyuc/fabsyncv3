"""Stable assigned boundaries and independently evolving owner workflows."""
from copy import deepcopy
import hashlib
import json

from .workspace import event, now, text, safe_file
from .reviews import validate_references

BOUNDARY_FIELDS=('title','purpose','success_criteria','owner','work_kind',
                 'goal_ids','requirement_ids','constraints','interfaces')


def boundary(row):
    return {k:deepcopy(row.get(k,[] if k.endswith('_ids') else '')) for k in BOUNDARY_FIELDS}


def token(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def assigner(row):
    # Legacy records did not retain the assigning authority. A human can review
    # these without guessing that an agent has authority over a human's goal.
    return row.get('assigner','human')


def evidence(state, refs, project, *, independent=False):
    validate_references(refs)
    if not any(r['kind'] in {'artifact','document','requirement','decision','external'} for r in refs):
        raise ValueError('Provide saved evidence for this conclusion; a web link alone is insufficient.')
    for ref in refs:
        kind,target=ref['kind'],ref['target']
        if kind=='artifact' and project is not None:
            from ..blender_packages import validate_reference
            validate_reference(project, safe_file(project,target), independent=independent)
        elif kind=='document':
            from .documents import resolve
            resolve(state,target)
        elif kind in {'requirement','decision'} and not any(r['id']==target for r in state[kind+'s']):
            raise ValueError('The cited evidence record is unavailable.')
        elif kind=='external' and target not in state.get('external_records',{}):
            raise ValueError('The cited exchange is unavailable.')


def propose(state, data, job, project=None):
    from .outcomes import get, scope_fields, stage
    row=get(state,data.get('outcome_key'))
    if job.get('outcome_key')!=row['key']:
        raise ValueError('An owner may propose an amendment only to its assigned outcome.')
    if data.get('expected_scope_revision')!=row['scope_revision']:
        raise ValueError('The amendment refers to an older assigned boundary.')
    if data.get('options_exhausted') is not True:
        raise ValueError('A goal amendment requires a conclusion that viable options are exhausted.')
    alternatives=data.get('alternatives')
    if not isinstance(alternatives,list) or not 1<=len(alternatives)<=16:
        raise ValueError('Explain the exhausted alternatives and their evidence.')
    checked=[]
    for item in alternatives:
        refs=item.get('references',[]);evidence(state,refs,project)
        checked.append({'option':text(item.get('option'),'Alternative',2000),
                        'conclusion':text(item.get('conclusion'),'Why this option cannot meet the goal',4000),
                        'references':deepcopy(refs)})
    changes=data.get('changes')
    if not isinstance(changes,dict) or not changes or set(changes)-set(BOUNDARY_FIELDS):
        raise ValueError('Propose explicit assigned-boundary changes.')
    proposed=scope_fields({**row,**changes},state)
    if boundary(proposed)==boundary(row):raise ValueError('The proposal does not change the assigned boundary.')
    from .requirement_amendments import bindings
    clean={'outcome_key':row['key'],'expected_scope_revision':row['scope_revision'],
           'framework_revision':state['framework']['revision'],'requirement_tokens':bindings(state,row),
           'assessment_job_id':row['assessments'][-1]['job_id'] if row.get('assessments') else job['id'],
           'assigner':assigner(row),'base':boundary(row),'proposed':proposed,'reason':text(data.get('reason'),'Infeasibility conclusion',6000),
           'options_exhausted':True,'alternatives':checked}
    identity=token(clean)
    catalog=state.setdefault('outcome_amendments',{})
    if identity in catalog:return catalog[identity]
    proposal={**clean,'id':identity,'status':'pending','at':now(),'job_id':job['id'],
              'history':[]}
    catalog[identity]=proposal
    if proposal['assigner']=='human':
        from .requests import create
        request=create(state,{'headline':'Review a proposed change: '+row['title'],
            'summary':proposal['reason'],'detail':'The owner reports that the viable options cannot meet the assigned goal. '
            'Review the current goal, proposed changes and saved alternatives before accepting or dismissing. The current goal is unchanged.',
            'options':[],'references':[],'action_type':'judgment','authority_area':'material_scope','goal_amendment_id':identity,
            'outcome_key':row['key']},'orchestrator')
        proposal['request_id']=request['id']
        delivery_id='human-amendment-'+identity
    else:
        delivery=stage(state,'Review this owner goal-amendment proposal against its exact base and saved alternatives: '+identity+
              '. The assigned goal is unchanged. Accept or dismiss it explicitly through outcome_amendment_reviews; '
              'do not rewrite the goal through a coordination plan. Continue unaffected authorized work.',
              parent=job['id'],trigger='outcome_amendment',identity='amendment-'+identity)
        delivery_id=delivery['id']
    job.setdefault('goal_amendment_ids',[]).append(identity)
    if job.get('on_completion',{}).get('action')=='orchestrator_review':
        job['completion_handoff']={'delivery_id':delivery_id,'goal_amendment_id':identity,'status':'pending','at':now()}
    event(state,'orchestrator','Owner proposes a goal amendment',row['title'])
    return proposal


def review(state, data, job):
    from .outcomes import get, edit
    if job.get('channel')!='orchestrator' or job.get('outcome_key'):
        raise ValueError('Only the assigner may decide an owner goal amendment.')
    p=state.get('outcome_amendments',{}).get(data.get('id'))
    if not p:raise ValueError('The goal-amendment proposal is unavailable.')
    if p['assigner']=='human' and job.get('actor')!='Human':
        raise ValueError('This goal was assigned by a human. Return the proposed change to that human for a decision.')
    action=data.get('action');reason=text(data.get('reason'),'Amendment disposition',4000)
    if action not in {'accept','dismiss'}:raise ValueError('Accept or dismiss the proposed amendment.')
    disposition={'action':action,'reason':reason,'expected_scope_revision':data.get('expected_scope_revision')}
    if p['status']!='pending':
        if p.get('disposition')==disposition:return p
        raise ValueError('This amendment already has a different disposition.')
    row=get(state,p['outcome_key'])
    if data.get('expected_scope_revision')!=p['expected_scope_revision']:
        raise ValueError('Review the exact proposal base revision.')
    plan_changed=False
    if action=='accept':
        from .requirement_amendments import check_bindings
        check_bindings(state,p.get('requirement_tokens'))
        if p.get('framework_revision')!=state['framework']['revision']:
            raise ValueError('The framework changed; reassess the goal proposal against the current scope.')
        if p['expected_scope_revision']!=row['scope_revision'] or p['base']!=boundary(row):
            raise ValueError('The assigned boundary changed; reassess the proposal against the current goal.')
        if p['assigner']!=assigner(row):raise ValueError('The assigning authority changed; reassess the proposal.')
        if row.get('assessments') and row['assessments'][-1]['job_id']!=p['assessment_job_id']:
            raise ValueError('A newer owner result superseded the infeasibility assessment; review it before changing the goal.')
        edit(state,{**boundary(p['proposed']),'key':row['key'],'expected_revision':row['scope_revision']},actor='Assigner review')
        for w in state.get('coordination_plan',{}).get('workstreams',[]):
            if w['key']==row['key']:
                w.update({k:deepcopy(row[k]) for k in BOUNDARY_FIELDS if k!='purpose'},
                         expected_scope_revision=row['scope_revision'],status='ready')
        plan_changed=True
    elif (row.get('goal_attainment')=='unachievable' and row.get('assessments')
          and row['assessments'][-1]['job_id']==p['job_id']
          and not any(j.get('outcome_key')==row['key'] and j['status'] in {'running','queued','held','stopping'} for j in state.get('jobs',[]))):
        # Retaining the goal is an explicit disposition, not an automatic retry
        # of the owner's exhausted approaches or effort allowance.
        row.update(status='deferred',next_step='Assigned goal retained. '+reason,updated_at=now())
        for w in state.get('coordination_plan',{}).get('workstreams',[]):
            if w['key']==row['key']:w.update(status='deferred',reason=reason,next_step=row['next_step'])
        plan_changed=True
    if plan_changed and state.get('coordination_plan'):
        plan=state['coordination_plan'];plan.update(revision=plan['revision']+1,at=now(),job_id=job.get('id'))
        state.setdefault('coordination_history',[]).append(deepcopy(plan))
    p.update(status='accepted' if action=='accept' else 'dismissed',disposition=disposition,reviewed_at=now())
    p['history'].append({'job_id':job.get('id'),'at':now(),**disposition})
    source=next((j for j in state.get('jobs',[]) if j['id']==p['job_id']),None)
    if source and (source.get('completion_handoff',{}).get('goal_amendment_id')==p['id'] or source.get('completion_handoff',{}).get('delivery_id')=='amendment-'+p['id']):
        source['completion_handoff'].update(status='reviewed',reviewed_at=now(),review_job_id=job.get('id'),
                                            disposition='goal_amendment_'+p['status'],reason=reason)
    if p.get('request_id'):
        from .requests import disposition as resolve
        request=next(d for d in state['decisions'] if d['id']==p['request_id'])
        resolve(state,request,'resolve',reason,job_id=job.get('id'))
    event(state,'orchestrator','Goal amendment '+p['status'],row['title']+' · '+reason)
    return p


def human_review(state,data):
    from .outcomes import stage
    p=review(state,{**data,'action':data.get('decision')},{'channel':'orchestrator','actor':'Human','id':'human-goal-amendment'})
    if p['status']=='accepted' and 'coordination_disposition' not in p:
        if state.get('project_control',{}).get('last_action')=='stop':
            p['coordination_disposition']='suppressed_project_stop'
        else:
            delivery=stage(state,'The human accepted exact goal amendment '+p['id']+'. Review the new assigned boundary and saved evidence. '
                  'Assign remaining authorized work or explicitly defer it; do not repeat completed work or infer new operational authority.',
                  trigger='goal_amendment_accepted',identity='accepted-amendment-'+p['id'])
            p['coordination_disposition']=delivery['id']
    return p


def workflow(state, row, data, job, project=None):
    """An owner edits its methods, never its assigned goal or authority."""
    if job.get('outcome_key')!=row['key']:raise ValueError('Only the assigned owner maintains this workflow.')
    previous=row.get('workflow',{})
    if data.get('expected_revision')!=previous.get('revision',0):
        raise ValueError('The owner workflow changed; inspect its latest revision.')
    items=data.get('activities')
    if not isinstance(items,list) or not 1<=len(items)<=32:
        raise ValueError('Use 1–32 useful workflow activities.')
    from .outcomes import key
    activities=[];keys=set()
    for item in items:
        identity=key(item.get('key'))
        if identity in keys:raise ValueError('Each activity needs a unique key.')
        keys.add(identity)
        status=item.get('status')
        if status not in {'ready','active','blocked','complete','deferred'}:raise ValueError('Invalid activity status.')
        waiting=item.get('waiting_for','')
        if not isinstance(waiting,str) or len(waiting)>4000:raise ValueError('Describe the precise missing input.')
        if status in {'blocked','deferred'} and not waiting.strip():raise ValueError('Blocked or deferred activities need a precise input or reason.')
        refs=item.get('references',[]);validate_references(refs)
        if status=='complete':evidence(state,refs,project)
        deps=item.get('depends_on',[])
        if not isinstance(deps,list) or len(deps)>32 or any(not isinstance(d,str) for d in deps):raise ValueError('Activity dependencies must name activity keys.')
        activities.append({'key':identity,'title':text(item.get('title'),'Activity result',500),
                           'status':status,'depends_on':list(dict.fromkeys(deps)),
                           'waiting_for':waiting.strip(),'references':deepcopy(refs)})
    lookup={a['key']:a for a in activities};visiting=set();visited=set()
    def visit(k):
        if k in visiting:raise ValueError('Activity dependencies contain a cycle.')
        if k in visited:return
        visiting.add(k)
        for dep in lookup[k]['depends_on']:
            if dep not in lookup:raise ValueError('An activity depends on an unknown activity.')
            visit(dep)
        visiting.remove(k);visited.add(k)
    for k in lookup:visit(k)
    for a in activities:
        if a['status']=='complete' and any(lookup[d]['status']!='complete' for d in a['depends_on']):
            raise ValueError('A completed activity cannot have unfinished dependencies.')
        from .delegation import missing
        if a['status']=='complete' and missing(state,row['key'],a['key']):
            raise ValueError('A completed activity still needs its agreed provider input.')
        from .coordination import missing_inputs
        if a['status']=='complete' and missing_inputs(state,row['key'],a['key']):
            raise ValueError('A completed activity still has an unresolved prerequisite.')
    clean={'revision':previous.get('revision',0)+1,'activities':activities,
           'independent_work':text(data.get('independent_work'),'Independent work considered and attempted',6000),
           'job_id':job['id'],'at':now()}
    if previous:row.setdefault('workflow_history',[]).append(deepcopy(previous))
    row['workflow']=clean
    return clean


def runnable(row,state=None):
    from .delegation import missing
    from .coordination import missing_inputs
    activities=row.get('workflow',{}).get('activities',[]);lookup={a['key']:a for a in activities}
    return [a for a in activities if a['status'] in {'ready','active'} and not a['waiting_for']
            and all(lookup[d]['status']=='complete' for d in a['depends_on'])
            and (state is None or not missing(state,row['key'],a['key']) and not missing_inputs(state,row['key'],a['key']))]
