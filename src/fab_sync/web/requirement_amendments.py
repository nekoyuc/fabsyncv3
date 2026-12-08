"""Same-ID requirement amendments with exact content guards and scope history."""
from copy import deepcopy
import hashlib
import json

from .workspace import event,identifier,now,text,safe_file
from .reviews import validate_references


def token(row):
    editorial = row.get('editorial_binding', {})
    if editorial and all(row.get(k) == editorial.get(k) for k in ('id', 'text', 'verification', 'status', 'content_revision')):
        return editorial['token']
    return hashlib.sha256(json.dumps({k:row.get(k) for k in ('id','text','verification','status','content_revision')},sort_keys=True).encode()).hexdigest()


def get(state,identity):
    row=next((r for r in state['requirements'] if r['id']==identity),None)
    if row is None:raise ValueError('Choose an existing requirement; an amendment preserves its ID.')
    return row


def remember(row, actor, reason, request_id):
    """Preserve the complete prior canonical version, including acceptance/status."""
    history={k:deepcopy(v) for k,v in row.items() if k not in {'content_history','content_token'}}
    history.update(content_token=token(row),amended_at=now(),amended_by=actor,reason=reason,request_id=request_id)
    row.setdefault('content_history',[]).append(history)
    row.update(content_revision=row.get('content_revision',1)+1, amended_at=now(), amended_by=actor)


def bindings(state,row):
    return {identity:token(get(state,identity)) for identity in row.get('requirement_ids',[])}


def check_bindings(state,expected):
    if expected and any(token(get(state,k))!=v for k,v in expected.items()):
        raise ValueError('The linked requirement wording or scope status changed. Reassess saved work against the current requirements before continuing.')


def changed_since(state,job):
    if 'requirement_tokens' in job:
        try:check_bindings(state,job['requirement_tokens']);return False
        except ValueError:return True
    row=state.get('outcomes',{}).get(job.get('outcome_key'))
    if not row:return False
    at=job.get('started_at') or job.get('created_at','')
    return any(get(state,k).get('amended_at','')>at for k in row.get('requirement_ids',[]))


def references(state,refs,project):
    validate_references(refs)
    for ref in refs:
        if ref['kind']=='artifact':safe_file(project,ref['target'])
        elif ref['kind']=='document':
            from .documents import resolve
            resolve(state,ref['target'])
        elif ref['kind']=='requirement':get(state,ref['target'])
        elif ref['kind']=='decision' and not any(d['id']==ref['target'] for d in state['decisions']):
            raise ValueError('The amendment references an unavailable decision.')
        elif ref['kind']=='external' and ref['target'] not in state.get('external_records',{}):
            raise ValueError('The amendment references an unavailable external record.')


def propose(state,data,project,*,actor='Orchestrator',job_id=None,outcome_key=None):
    row=get(state,data.get('id'))
    if data.get('expected_content_token')!=token(row):raise ValueError('The requirement changed. Review its current wording and scope status before amending it.')
    if outcome_key and row['id'] not in state['outcomes'][outcome_key]['requirement_ids']:
        raise ValueError('An owner may propose amendments only to requirements linked to its outcome.')
    body={k:text(data.get(k),k,16000) for k in ('text','verification','reason')}
    if body['text']==row['text'] and body['verification']==row['verification']:
        raise ValueError('The amendment must change the requirement wording or verification.')
    readiness=data.get('readiness','ready')
    if readiness not in {'draft','ready'}:raise ValueError('Choose draft or ready amendment review state.')
    refs=deepcopy(data.get('references',[]));references(state,refs,project)
    if data.get('change_kind') == 'editorial':
        if body['verification'] != row['verification']:
            raise ValueError('An editorial correction cannot change the verification method; propose a material scope amendment.')
        prior_token = token(row)
        remember(row, actor, body['reason'], job_id)
        row.update(text=body['text'], amended_at=now(), amended_by=actor)
        row['editorial_binding'] = {k:row.get(k) for k in ('id','text','verification','status','content_revision')}
        row['editorial_binding']['token'] = prior_token
        row.setdefault('editorial_history', []).append({'at':now(),'actor':actor,'reason':body['reason'],
            'before':row['content_history'][-1]['text'],'after':body['text'],'references':refs,'job_id':job_id})
        event(state,'orchestrator','Editorial requirement correction recorded',body['reason'])
        return {'id':row['id'],'status':'editorial_applied','result_content_token':prior_token}
    identity=hashlib.sha256(json.dumps([row['id'],token(row),body['text'],body['verification']],sort_keys=True).encode()).hexdigest()[:24]
    proposals=state.setdefault('requirement_amendments',{})
    if identity in proposals:return proposals[identity]
    proposal={'id':identity,'requirement_id':row['id'],'expected_content_token':token(row),**body,
        'readiness':readiness,'open_questions':str(data.get('open_questions',''))[:6000],
        'references':refs,'status':'pending','at':now(),'actor':actor,'job_id':job_id,'outcome_key':outcome_key}
    proposals[identity]=proposal
    if readiness=='ready':
        from .requests import create
        request=create(state,{'headline':'Review a requirement correction',
            'summary':body['reason'],'detail':body['text'], 'options':[],
            'references':refs,'authority_area':'material_scope','requirement_amendment_id':identity,
            'human_action':{'action':'Review the exact amendment','completion':'Accept revised wording or retain the current requirement.'}},'orchestrator')
        proposal['request_id']=request['id']
    event(state,'requirements','Requirement amendment prepared',body['text'])
    return proposal


def apply(state,data,project):
    request_id=text(data.get('request_id'),'Submission identifier',100)
    signature=json.dumps(data,sort_keys=True)
    previous=state.setdefault('requirement_amendment_actions',{}).get(request_id)
    if previous:
        if previous['signature']!=signature:raise ValueError('This submission identifier was already used for a different amendment.')
        return deepcopy(previous['result'])
    row=get(state,data.get('id'))
    if data.get('expected_content_token')!=token(row):raise ValueError('The requirement changed. Reopen its current wording before applying the amendment.')
    actor=text(data.get('actor','Human designer'),'Actor',160)
    if data.get('amendment_id'):
        proposal=state.get('requirement_amendments',{}).get(data['amendment_id'])
        if not proposal or proposal['requirement_id']!=row['id'] or proposal['status']!='pending':
            raise ValueError('Choose an available amendment for this exact requirement.')
        if proposal['expected_content_token']!=token(row):raise ValueError('The amendment predates the current requirement. Prepare a fresh amendment.')
        if any(k in data and data[k]!=proposal[k] for k in ('text','verification','reason')):
            raise ValueError('The reviewed amendment wording changed. Prepare it as a new amendment before applying it.')
    else:proposal=propose(state,data,project,actor=actor)
    mode=data.get('mode','needs_review')
    if mode not in {'needs_review','accept','preserve_acceptance'}:raise ValueError('Choose scope review, explicit acceptance or recording of already-accepted wording.')
    if mode=='accept' and proposal['readiness']!='ready':raise ValueError('Prepare the amendment for review before accepting its scope.')
    acceptance_refs=deepcopy(data.get('acceptance_references',[]))
    acceptance_note=str(data.get('acceptance_note','')).strip()[:12000]
    if mode=='preserve_acceptance':
        if row['status']!='accepted' or not acceptance_note or not acceptance_refs:
            raise ValueError('Preserving acceptance requires an accepted requirement and the existing acceptance note and evidence.')
        if any(r.get('kind') not in {'decision','document','artifact'} for r in acceptance_refs):
            raise ValueError('Link the saved acceptance record or evidence for this wording.')
        references(state,acceptance_refs,project)
    remember(row,actor,proposal['reason'],request_id)
    row.update(text=proposal['text'],verification=proposal['verification'],
        amended_at=now(),amended_by=actor,amendment_id=proposal['id'])
    if mode=='preserve_acceptance':
        row['amendment_acceptance_basis']={'note':acceptance_note,'references':acceptance_refs,'recorded_at':now(),'recorded_by':actor}
    else:
        row.update(status='accepted' if mode=='accept' else 'needs_review',readiness=proposal['readiness'],
            review_reason=proposal['reason'],open_questions=proposal['open_questions'],readiness_at=now(),readiness_by=actor)
        if mode=='accept':row.update(reviewed_at=now(),reviewed_by=actor,review_note=acceptance_note or proposal['reason'])
    proposal.update(status='applied',applied_at=now(),applied_by=actor,mode=mode,result_content_token=token(row))
    for request in state.get('decisions',[]):
        if request.get('requirement_amendment_id')==proposal['id']:
            request.update(status='answered',request_state='resolved',answered_at=now(),answered_by=actor,
                answer='Canonical requirement updated: '+mode)
            request.setdefault('responses',[]).append({'id':identifier(),'revision':request.get('request_revision',1),
                'answer':request['answer'],'at':now(),'actor':actor,'submission_id':request_id})
    event(state,'requirements','Requirement wording updated',row['text']+' · existing ID '+row['id']+' · '+actor)
    from .outcomes import stage
    delivery=stage(state,'Assess the saved same-ID amendment to requirement '+row['id']+'. Canonical wording and verification are recorded. '
        +'Keep acceptance and validation distinct; do not ask for settled approval again. Continue only affected authorized work. '
        +'Current content token: '+token(row),trigger='requirement_review')
    result={'requirement':deepcopy(row),'content_token':token(row),'amendment_id':proposal['id'],'delivery_id':delivery['id']}
    state['requirement_amendment_actions'][request_id]={'signature':signature,'result':deepcopy(result)}
    return result


def dismiss(state, data):
    proposal=state.get('requirement_amendments',{}).get(data.get('amendment_id'))
    if not proposal:
        raise ValueError('Choose an available requirement amendment.')
    if proposal['status']=='dismissed':
        return deepcopy(proposal)
    if proposal['status']!='pending':
        raise ValueError('This amendment has already been applied.')
    if data.get('expected_content_token')!=token(get(state,proposal['requirement_id'])):
        raise ValueError('The requirement changed. Reopen the current record before retaining it.')
    reason=text(data.get('reason'),'Reason for retaining the current requirement',6000)
    proposal.update(status='dismissed',dismissed_at=now(),dismissed_by='Human designer',disposition_reason=reason)
    for request in state.get('decisions',[]):
        if request.get('requirement_amendment_id')==proposal['id']:
            request.update(status='answered',request_state='resolved',answered_at=now(),answered_by='Human designer',
                           answer='Current canonical requirement retained. '+reason)
            request.setdefault('responses',[]).append({'id':identifier(),'revision':request.get('request_revision',1),
                'answer':request['answer'],'at':now(),'actor':'Human designer'})
    event(state,'requirements','Requirement amendment dismissed',reason)
    return deepcopy(proposal)


def snapshot(state):
    for row in state['requirements']:row['content_token']=token(row)
    for p in state.get('requirement_amendments',{}).values():
        row=get(state,p['requirement_id']);p['stale']=p['expected_content_token']!=token(row) if p['status']=='pending' else False
    for request in state.get('decisions',[]):
        identity=request.get('requirement_amendment_id')
        if identity:
            proposal=state.get('requirement_amendments',{}).get(identity)
            request['amendment_stale']=not proposal or proposal.get('stale',False)
