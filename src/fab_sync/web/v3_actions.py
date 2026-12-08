"""Independently commit safe report actions; preserve conflicts for local reconciliation.

Plans, framework decisions, assignments, owner results and publications remain one
atomic dependent delivery. None of these handlers perform an external operation.
"""
from copy import deepcopy

from .v3_policy import digest
from .workspace import now, safe_file, ARTIFACT_EXTENSIONS

INDEPENDENT={'propose_requirement','review_requirement','describe_output','save_idea','amend_requirement',
             'revise_effort','dispose_effort','resolve_conflict'}


def target(action):
    value=action['value']
    return next((str(value[k]) for k in ('task_id','id','path','conflict_id') if value.get(k)), '')


def apply_one(state, action, job, project):
    kind,value=action['kind'],action['value']
    if value.get('references'):
        from .ownership import evidence
        evidence(state,value['references'],project)
    if job.get('outcome_key'):
        row=state['outcomes'][job['outcome_key']]
        from .scope import check
        from .requirement_amendments import check_bindings
        check(state,job,row);check_bindings(state,job.get('requirement_tokens'))
        if row['scope_revision']!=job['outcome_scope_revision']:
            raise ValueError('The affected owner boundary changed before this action could be saved.')
    if kind=='propose_requirement':
        from .reviews import is_progress_note,review_metadata
        if is_progress_note(value['text']):raise ValueError('A requirement must describe a product outcome or constraint.')
        existing=next((r for r in state['requirements'] if r['text']==value['text']),None)
        if existing:return existing['id']
        identity=digest([job['id'],action])[:16];at=now()
        state['requirements'].append({**deepcopy(value),'id':identity,'status':'proposed','source':job['channel'],
            'created_at':at,**review_metadata(value,job['channel'],at),'source_job_id':job['id']})
        return identity
    if kind=='review_requirement':
        from .requirement_amendments import get
        from .reviews import review_metadata
        row=get(state,value['id'])
        if row['status'] not in {'proposed','needs_review'}:raise ValueError('This requirement no longer needs a readiness review.')
        if max(row.get('reviewed_at',''),row.get('review_requested_at',''))>job.get('started_at',job['created_at']):
            raise ValueError('Newer client feedback needs reassessment before this readiness review.')
        row.update(review_metadata(value,job['channel'],now()));return row['id']
    if kind=='describe_output':
        from .design import save_artifact
        path=safe_file(project,value['path'])
        if path.suffix.lower() not in ARTIFACT_EXTENSIONS:raise ValueError('Unsupported shared output file.')
        return save_artifact(state,value,job['channel'],job_id=job['id'],project=project)
    if kind=='save_idea':
        from .sketchbook import add
        return add(state,value,project,actor=job['channel'],job_id=job['id'])
    if kind=='amend_requirement':
        from .requirement_amendments import propose
        return propose(state,value,project,actor='Orchestrator',job_id=job['id'])
    if kind in {'revise_effort','dispose_effort'}:
        from .effort import review
        field='effort_revisions' if kind=='revise_effort' else 'effort_decisions'
        review(state,{field:[value]},job,project);return value['task_id']
    if kind=='resolve_conflict':
        conflict=state.get('action_conflicts',{}).get(value['conflict_id'])
        if not conflict or conflict['status']!='open':raise ValueError('Choose an open action conflict.')
        if job.get('outcome_key') and conflict.get('outcome_key')!=job['outcome_key']:
            raise ValueError('An owner resolves only its own action conflicts.')
        disposition=value.get('disposition')
        if disposition not in {'superseded','deferred','discarded'}:raise ValueError('Use an explicit conflict disposition.')
        from .workspace import text
        reason=text(value.get('reason'),'Conflict disposition',4000)
        if disposition=='superseded':
            receipt=state.get('action_receipts',{}).get(value.get('replacement_receipt_id'))
            if not receipt or receipt['kind']!=conflict['kind'] or receipt['target']!=conflict['target']:
                raise ValueError('Name a saved replacement receipt for the same action and affected record.')
        conflict.update(status=disposition,reason=reason,resolved_at=now(),resolved_by=job['id'],
            replacement_receipt_id=value.get('replacement_receipt_id'))
        return conflict['id']
    raise ValueError('This action requires atomic dependent delivery.')


def partition(state, raw, job, project):
    """Each independent action commits or conflicts on its own candidate state."""
    central=[];errors=[]
    continued={a['value'].get('continues_task_id') for a in raw['actions'] if a['kind']=='assign'}
    for index,action in enumerate(raw['actions']):
        kind=action['kind']
        # A revision funding a continuation is part of that same dependent delivery.
        if kind not in INDEPENDENT or (kind=='revise_effort' and action['value'].get('task_id') in continued):
            central.append(action);continue
        identity=digest([job['id'],action])[:24]
        if identity in state.get('action_receipts',{}):continue
        candidate=deepcopy(state)
        try:
            result=apply_one(candidate,action,job,project)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            conflict={'id':identity,'kind':kind,'target':target(action),'status':'open','reason':str(exc),
                'payload':deepcopy(action['value']),'job_id':job['id'],'outcome_key':job.get('outcome_key'),'action_index':index,'at':now()}
            state.setdefault('action_conflicts',{})[identity]=conflict
            errors.append(identity+': '+str(exc));continue
        candidate.setdefault('action_receipts',{})[identity]={'id':identity,'job_id':job['id'],'action_index':index,
            'kind':kind,'target':target(action),'at':now(),'result':deepcopy(result)}
        for conflict in candidate.get('action_conflicts',{}).values():
            if (conflict['status']=='open' and conflict['job_id']==job['id'] and target(action)
                    and conflict['kind']==kind and conflict['target']==target(action)):
                conflict.update(status='superseded',resolved_at=now(),resolved_by=job['id'],
                    reason='A corrected action for the same record was committed.',replacement_receipt_id=identity)
        state.clear();state.update(candidate)
    return {**raw,'actions':central},errors
