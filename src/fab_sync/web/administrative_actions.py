"""Versioned human action proposals, idempotent application and canonical receipts.

These operations never dispatch owners. Record assessments supplement retained
owner reports; funding consumes a specific approval exactly once.
"""
from copy import deepcopy
import hashlib
import math

from . import effort
from .ownership import boundary, token, evidence
from .workspace import now, identifier, text, event, safe_file

EXPLANATION=('exists','changed','uncertainties','references')


def retire_current(state,request,reason,*,pending_only=False):
    identity=request.get('administrative_action_id')
    if not identity:return
    action=state.get('administrative_actions',{}).get(identity)
    if pending_only and action and action['status']=='applied':return
    if action and action['status']=='proposed':
        action.update(status='superseded',superseded_at=now(),superseded_reason=reason)
    history=request.setdefault('administrative_action_history',[])
    if identity not in history:history.append(identity)
    request.pop('administrative_action_id',None)
    request.pop('administrative_action',None)


def source_row(row):
    return {**row,**row.get('owner_report',{})}


def canonical(value):
    if isinstance(value,list):return [canonical(v) for v in value]
    if isinstance(value,dict):
        if value.get('kind') in {'artifact','document'} and isinstance(value.get('target'),str):
            return {k:canonical(v) for k,v in value.items() if k not in {'file_key','document_id','document_version','canonical_title'}}
        return {k:canonical(v) for k,v in value.items()}
    return value


def source_token(row):
    row=source_row(row)
    return token(canonical({'boundary':boundary(row),'scope_revision':row['scope_revision'],
        'session_id':row.get('session_id'),'updated_at':row.get('updated_at'),
        **{k:row.get(k) for k in EXPLANATION},'workflow':row.get('workflow'),
        'last_assessment':row.get('assessments',[])[-1:]}))


def pins(state,refs,project):
    evidence(state,refs,project)
    result=[]
    for ref in refs:
        kind,target=ref['kind'],ref['target']
        if kind=='artifact':
            digest=hashlib.sha256()
            with safe_file(project,target).open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
            fingerprint=digest.hexdigest()
        elif kind=='document':
            from .documents import resolve
            _,version=resolve(state,target)
            fingerprint=token(version)
        elif kind in {'decision','requirement'}:
            row=next(r for r in state[kind+'s'] if r['id']==target)
            # Replies and follow-up revisions must not invalidate an immutable
            # source approval. The exact approval is independently pinned below.
            fingerprint=token({'id':target}) if kind=='decision' else token(row)
        elif kind=='external':fingerprint=token(state['external_records'][target])
        else:fingerprint=token(ref)
        result.append({'kind':kind,'target':target,'sha256':fingerprint})
    return result


def _request(state,identity):
    row=next((q for q in state['decisions'] if q['id']==identity),None)
    if not row:raise ValueError('The action request is unavailable.')
    if row.get('goal_amendment_id') or row.get('requirement_amendment_id') or row.get('review_target'):
        raise ValueError('Use the dedicated scope-review operation for this request.')
    return row


def _approval(request,response_id):
    response=next((r for r in request.get('responses',[]) if r['id']==response_id),None)
    if not response or response.get('actor')!='Human' or response.get('event_occurred') is False:
        raise ValueError('Name the exact saved human approval, not a model statement or status-only reply.')
    instruction=next((i for i in request.get('instruction_history',[]) if i['revision']==response['revision']),None)
    if not instruction:raise ValueError('The approval instructions are unavailable.')
    return {'response':deepcopy(response),'instruction':deepcopy(instruction)}


def _live(state,key):
    return any(j.get('outcome_key')==key and (j.get('status') in effort.LIVE or j.get('execution_unsettled'))
               for j in state.get('jobs',[])) or any(d.get('outcome_key')==key and d.get('status')=='pending'
               for d in state.get('outcome_outbox',[])) or any(
        j.get('outcome_key')==key and j.get('status') not in {'complete','failed','interrupted','cancelled','rejected'}
        for j in state.get('external_owner_jobs',{}).values())


def _spent(state,account):
    job=effort.latest(state,account)
    if not job or job.get('status') in effort.LIVE or job.get('execution_unsettled'):
        raise ValueError('Funding requires the latest settled owner return.')
    spent=job.get('budget_used',0)+effort.elapsed(job)
    if not math.isfinite(spent) or spent<0:raise ValueError('Consumed effort must be finite and nonnegative.')
    return job,round(spent,6)


def _guard(state,operation):
    from .outcomes import get
    row=get(state,operation['outcome_key'])
    guard={'framework_revision':state['framework']['revision'],'scope_revision':row['scope_revision'],
           'boundary':boundary(row),'session_id':row.get('session_id')}
    from .requirement_amendments import bindings
    guard['requirement_tokens']=bindings(state,row)
    if operation['kind']=='effort_grant':
        if state['framework'].get('aligned_revision')!=state['framework']['revision']:
            raise ValueError('Funding requires the currently agreed framework.')
        account=state.get('effort_accounts',{}).get(operation['account_id'])
        if not account or account['outcome_key']!=row['key']:raise ValueError('Choose the existing effort account for this outcome.')
        effort.check_scope(state,account)
        job,spent=_spent(state,account)
        if row.get('goal_attainment')=='achieved':raise ValueError('Do not fund an achieved goal.')
        guard.update(account_revision=account['revision'],account_token_version=2,account_token=token(canonical(account)),
                     latest_task_id=job['id'],consumed_seconds=spent)
    else:
        guard.update(source_token=source_token(row),assessment_id=row.get('record_assessment',{}).get('action_id'))
    return guard


def _operation(data):
    if not isinstance(data,dict):raise ValueError('Supply a structured administrative action.')
    common={'kind','outcome_key','reason','references'}
    kind=data.get('kind')
    specific=({'account_id','authorized_total_seconds','revision_ceiling_seconds','stage','clear_estimate_only'} if kind=='effort_grant'
              else {'exists','changed','uncertainties','workflow_notes'} if kind=='outcome_assessment' else None)
    if kind=='effort_grant' and data.get('grant_mode')=='additional':
        specific={'account_id','grant_mode','additional_seconds','stage','clear_estimate_only'}
    elif kind=='effort_grant' and 'grant_mode' in data:
        if data['grant_mode']!='total':raise ValueError('Choose an explicit total or additional allowance.')
        specific=specific|{'grant_mode'}
    if specific is None or set(data)!=common|specific:raise ValueError('Unknown or unsupported administrative action fields.')
    result={**deepcopy(data),'reason':text(data.get('reason'),'Action rationale',6000)}
    from .outcomes import key
    result['outcome_key']=key(data.get('outcome_key'))
    if kind=='effort_grant':
        result['account_id']=text(data['account_id'],'Existing account ID',120)
        result['grant_mode']=data.get('grant_mode','total')
        for field in (('additional_seconds',) if result['grant_mode']=='additional' else ('authorized_total_seconds','revision_ceiling_seconds')):
            if type(data[field]) is not int or data[field]<1:raise ValueError('Funding totals and ceilings must be positive integers.')
        result['stage']=text(data['stage'],'Permitted work and exclusions',6000)
        if type(data['clear_estimate_only']) is not bool:raise ValueError('Explicitly retain or release estimate-only funding restrictions.')
    else:
        for field in ('exists','changed'):result[field]=text(data[field],field,6000)
        if not isinstance(data['uncertainties'],list) or len(data['uncertainties'])>16:raise ValueError('Supply at most16 uncertainties.')
        result['uncertainties']=[text(v,'Uncertainty',2000) for v in data['uncertainties']]
        notes=data['workflow_notes']
        if not isinstance(notes,list) or len(notes)>32:raise ValueError('Supply at most32 evidence-only activity notes.')
        seen=set()
        for note in notes:
            if (not isinstance(note,dict) or set(note)!={'activity_key','waiting_for'}
                    or not isinstance(note['activity_key'],str) or note['activity_key'] in seen):
                raise ValueError('Name each assessed workflow activity once, without changing its status or dependencies.')
            seen.add(note['activity_key']);text(note['waiting_for'],'Activity assessment',4000)
    return result


def validate_grant(state,operation,guard,maximum):
    account=state['effort_accounts'][operation['account_id']]
    total,ceiling=operation['authorized_total_seconds'],operation['revision_ceiling_seconds']
    if type(maximum) is not int or not account['authorized_total_seconds']<total<=ceiling<=maximum:
        raise ValueError('The cumulative total must increase within the reviewed ceiling and configured account limit; model-turn duration is separate.')
    if ceiling<account['policy']['revision_ceiling_seconds']:raise ValueError('This grant cannot shrink an existing ceiling.')
    if total<=guard['consumed_seconds']:raise ValueError('The grant must exceed current consumed effort.')
    restricted=account.get('restricted_stage')
    if restricted and (restricted!='estimate_only' or not operation['clear_estimate_only']):
        raise ValueError('This proposal does not explicitly authorize release of the existing funding-stage restriction.')
    if operation['clear_estimate_only'] and restricted!='estimate_only':raise ValueError('No estimate-only restriction is present to release.')


def prepare(state,data,project,*,allow_prior_approval=False,maximum=effort.DEFAULT_MAX_ACCOUNT_SECONDS):
    allowed={'request_id','expected_request_revision','operation','approved_response_id'}
    if not isinstance(data,dict) or set(data)-allowed:raise ValueError('Supply exact action preparation fields.')
    request=_request(state,data.get('request_id'))
    if type(data.get('expected_request_revision')) is not int or request.get('request_revision',1)!=data['expected_request_revision']:
        raise ValueError('The request changed; read its latest instructions.')
    if request.get('request_state','needs_input')!='needs_input':raise ValueError('The request is no longer awaiting action.')
    if state.get('is_example'):raise ValueError('The example project cannot apply administrative actions.')
    operation=_operation(data.get('operation'))
    if operation['kind']=='effort_grant':
        account=state.get('effort_accounts',{}).get(operation['account_id'])
        if not account:raise ValueError('Choose an existing effort account.')
        base=account['authorized_total_seconds']
        operation['base_authorized_total_seconds']=base
        if operation['grant_mode']=='additional':
            total=base+operation['additional_seconds']
            operation.update(authorized_total_seconds=total,
                             revision_ceiling_seconds=max(total,account['policy']['revision_ceiling_seconds']))
        else:operation['additional_seconds']=operation['authorized_total_seconds']-base
    if _live(state,operation['outcome_key']):raise ValueError('Reconcile active, held, pending or unsettled outcome work before preparing an action.')
    approval=None
    if data.get('approved_response_id'):
        if not allow_prior_approval:raise ValueError('Only an administrator may explicitly adopt a prior unstructured approval.')
        approval=_approval(request,data['approved_response_id'])
    guard=_guard(state,operation)
    if operation['kind']=='effort_grant':validate_grant(state,operation,guard,maximum)
    if operation['kind']=='outcome_assessment':
        row=state['outcomes'][operation['outcome_key']]
        keys={a['key'] for a in row.get('workflow',{}).get('activities',[])}
        if any(n['activity_key'] not in keys for n in operation['workflow_notes']):raise ValueError('An activity note refers to an unavailable owner activity.')
    proposal={'request_id':request['id'],'request_revision':request.get('request_revision',1),
        'instruction_token':token({k:request.get(k) for k in ('headline','summary','detail','options','request_when')}),
        'responses_token':token(canonical(request.get('responses',[]))),'operation':operation,'guards':guard,
        'evidence_pins':pins(state,operation['references'],project),'prior_approval':approval}
    digest=token(proposal)
    prior=next((a for a in state.get('administrative_actions',{}).values() if a['proposal_digest']==digest),None)
    if prior:return deepcopy(prior)
    retire_current(state,request,'Replaced by a newly reviewed proposal.')
    action={**proposal,'id':identifier(),'proposal_digest':digest,'status':'proposed','created_at':now()}
    state.setdefault('administrative_actions',{})[action['id']]=action
    request['administrative_action_id']=action['id']
    event(state,'orchestrator','Administrative action ready for review',operation['reason'])
    return deepcopy(action)


def _used_approval(state,identity):
    for action in state.get('administrative_actions',{}).values():
        if action.get('receipt',{}).get('approval_response_id')==identity:return True
    for section in ('motion_work_funding','legacy_estimate_funding'):
        for record in state.get(section,{}).values():
            if record.get('approval',{}).get('id')==identity or record.get('approval_response_id')==identity:return True
    return False


def apply(state,identity,digest,project,*,maximum=effort.DEFAULT_MAX_ACCOUNT_SECONDS,adopt_prior_approval=False):
    action=state.get('administrative_actions',{}).get(identity)
    if not action or action['proposal_digest']!=digest:raise ValueError('Review the exact saved action proposal before applying it.')
    if action['status']=='applied':return deepcopy(action['receipt'])
    if action['status']!='proposed':raise ValueError('This action proposal was superseded.')
    request=_request(state,action['request_id'])
    if (request.get('request_revision',1)!=action['request_revision'] or request.get('request_state','needs_input')!='needs_input'
            or request.get('administrative_action_id')!=identity
            or token({k:request.get(k) for k in ('headline','summary','detail','options','request_when')})!=action['instruction_token']
            or token(canonical(request.get('responses',[])))!=action['responses_token']):
        raise ValueError('Request instructions or replies changed; prepare a fresh action.')
    operation=action['operation'];key=operation['outcome_key']
    if _live(state,key):raise ValueError('Outcome work is active, pending, held or unsettled; do not apply this action.')
    if _guard(state,operation)!=action['guards']:raise ValueError('The account, source report or assigned boundary changed; prepare a fresh action.')
    if pins(state,operation['references'],project)!=action['evidence_pins']:raise ValueError('The cited evidence changed; review the source again.')
    prior=action['prior_approval']
    if prior:
        if adopt_prior_approval is not True:raise ValueError('Explicitly confirm adoption of the prior human approval for these exact changes.')
        approval_id=prior['response']['id']
        if _approval(request,approval_id)!=prior:raise ValueError('The original approval changed.')
    else:approval_id='action-approval-'+identity
    if operation['kind']=='effort_grant' and _used_approval(state,approval_id):raise ValueError('This approval already funded an account; return its existing receipt, never grant twice.')
    if operation['kind']=='effort_grant':validate_grant(state,operation,action['guards'],maximum)
    receipt={'id':identity,'kind':operation['kind'],'request_id':request['id'],'request_revision':action['request_revision'],
        'artifact_path':'artifacts/webui/administrative-actions/'+identity+'.json',
        'proposal_digest':digest,'outcome_key':key,'applied_at':now(),'actor':'Human via supported administrative action',
        'approval_response_id':approval_id,'authorization_basis':'administrator_adopted_prior_human_approval' if prior else 'human_reviewed_exact_proposal',
        'dispatch_created':False,'evidence_pins':deepcopy(action['evidence_pins'])}
    row=state['outcomes'][key]
    if operation['kind']=='effort_grant':
        account=state['effort_accounts'][operation['account_id']]
        total,ceiling=operation['authorized_total_seconds'],operation['revision_ceiling_seconds']
        spent=action['guards']['consumed_seconds']
        account.setdefault('history',[]).append({k:deepcopy(v) for k,v in account.items() if k!='history'})
        account.update(revision=account['revision']+1,authorized_total_seconds=total,consumed_at_decision=spent,
            funding_record_id=identity,reason=operation['reason'],updated_at=receipt['applied_at'],references=deepcopy(operation['references']),
            work_stage_authority={'approval_id':approval_id,'stage':operation['stage'],'record_id':identity})
        account['policy'].update(revision_ceiling_seconds=ceiling,reason=operation['reason'])
        pending=state.get('effort_requests',{}).get(action['guards']['latest_task_id'])
        if pending and pending.get('status')=='pending' and pending.get('account_id')==account['id']:
            pending.update(status='revised',decided_by=identity,reason=operation['reason'],funding_record_id=identity)
        if operation['clear_estimate_only']:
            for field in ('restricted_stage','restricted_cumulative_limit_seconds','max_turn_seconds'):account.pop(field,None)
        receipt.update(account_id=account['id'],account_revision=account['revision'],authorized_total_seconds=total,
            grant_mode=operation.get('grant_mode','total'),base_authorized_total_seconds=operation.get('base_authorized_total_seconds'),
            additional_seconds=operation.get('additional_seconds'),
            revision_ceiling_seconds=ceiling,consumed_seconds=spent,effective_remaining_seconds=total-spent,
            cleared_estimate_only=operation['clear_estimate_only'],
            owner=row['owner'],session_id=row.get('session_id'))
    else:
        assessment={'action_id':identity,'source_token':source_token(row),'at':receipt['applied_at'],
            'reason':operation['reason'],**{k:deepcopy(operation[k]) for k in EXPLANATION},
            'workflow_notes':deepcopy(operation['workflow_notes'])}
        row.setdefault('record_assessment_history',[]).append(deepcopy(assessment))
        row['record_assessment']=assessment
        receipt.update(source_token=assessment['source_token'],owner=row['owner'],session_id=row.get('session_id'),
            assessment={k:deepcopy(assessment[k]) for k in (*EXPLANATION,'workflow_notes')},
            preserved_status=row['status'],preserved_goal_attainment=row.get('goal_attainment'))
    action.update(status='applied',receipt=deepcopy(receipt))
    action['authorization']={'id':approval_id,'actor':'Human','at':receipt['applied_at'],
        'proposal_digest':digest,'basis':receipt['authorization_basis'],'prior_approval':deepcopy(prior)}
    event(state,'orchestrator','Administrative action applied',operation['reason'])
    return receipt


def project_assessments(state):
    """Read projection: source reports and canonical state-machine fields stay intact."""
    for row in state.get('outcomes',{}).values():
        assessment=row.get('record_assessment')
        if not assessment:continue
        active=assessment['source_token']==source_token(row)
        row['record_assessment']={**assessment,'current':active}
        if not active:continue
        source=source_row(row)
        row['owner_report']={k:deepcopy(source.get(k)) for k in (*EXPLANATION,'updated_at','workflow')}
        if source.get('workflow'):row['workflow']=deepcopy(source['workflow'])
        row.update({k:deepcopy(assessment[k]) for k in EXPLANATION},updated_at=assessment['at'])
        for activity in row.get('workflow',{}).get('activities',[]):
            note=next((n for n in assessment['workflow_notes'] if n['activity_key']==activity['key']),None)
            if note:activity.update(owner_waiting_for=activity['waiting_for'],waiting_for=note['waiting_for'])


def read(state,identity):
    action=state.get('administrative_actions',{}).get(identity)
    if not action:raise ValueError('Administrative action not found.')
    result=deepcopy(action);operation=action['operation']
    result['stale']=stale(state,action)
    if operation['kind']=='effort_grant':result['current_readback']=deepcopy(state['effort_accounts'][operation['account_id']])
    else:
        view=deepcopy(state);project_assessments(view)
        row=view['outcomes'][operation['outcome_key']]
        result['current_readback']={k:deepcopy(row.get(k)) for k in (*EXPLANATION,'updated_at','record_assessment','owner_report','status','goal_attainment','workflow')}
    return result


def stale(state,action):
    if action['status']!='proposed':return False
    try:
        request=_request(state,action['request_id'])
        return (request.get('request_revision',1)!=action['request_revision']
            or request.get('request_state','needs_input')!='needs_input'
            or request.get('administrative_action_id')!=action['id']
            or token({k:request.get(k) for k in ('headline','summary','detail','options','request_when')})!=action['instruction_token']
            or token(canonical(request.get('responses',[])))!=action['responses_token']
            or _live(state,action['operation']['outcome_key']) or _guard(state,action['operation'])!=action['guards'])
    except (ValueError,KeyError):return True


def enrich_requests(state):
    for request in state['decisions']:
        request.pop('administrative_action',None)
        request.pop('historical_administrative_actions',None)
        identity=request.get('administrative_action_id')
        history=[]
        for action in state.get('administrative_actions',{}).values():
            if action['request_id']!=request['id']:continue
            current=(action['id']==identity and action['request_revision']==request.get('request_revision',1)
                     and action['status'] in {'proposed','applied'} and not stale(state,action))
            if current:request['administrative_action']=deepcopy(action)
            else:history.append({'id':action['id'],'status':action['status'],'stale':stale(state,action),
                                 'request_revision':action['request_revision']})
        if history:request['historical_administrative_actions']=history


def verify_receipt(state,request,identity):
    action=state.get('administrative_actions',{}).get(identity)
    if not action or action['status']!='applied' or action['request_id']!=request['id']:
        raise ValueError('A reported application needs its applied action receipt for this request.')
    return deepcopy(action['receipt'])


def export_receipt(workspace,slug,identity):
    from fab_sync.project_registry import write_json,read_json
    state=workspace.snapshot(slug);action=state['administrative_actions'][identity]
    project=workspace.location(slug)
    path=project/action['receipt']['artifact_path']
    if not path.parent.resolve().is_relative_to(project) or path.is_symlink():
        raise ValueError('The action receipt must remain inside application-owned project storage.')
    payload=canonical({k:deepcopy(action[k]) for k in ('id','proposal_digest','operation','guards','prior_approval','authorization','receipt')})
    if path.exists():
        if canonical(read_json(path,{}))!=payload:raise ValueError('The saved receipt artifact changed; canonical API read-back remains available.')
    else:write_json(path,payload)
    return str(path.relative_to(project))
