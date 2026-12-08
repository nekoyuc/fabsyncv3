"""Human-authorized project intake; never resume a native Codex conversation."""
from copy import deepcopy
import re

from .workspace import text,now
from .runtime_wait import observation_view

MAX_INTAKE_MESSAGE_CHARS = 64000


def _attachment_refs(data):
    refs = data.get('attachments', [])
    if (not isinstance(refs, list) or len(refs) > 20
            or any(not isinstance(ref, str) or not re.fullmatch(r'[a-f0-9]{16}@[1-9][0-9]*', ref) for ref in refs)
            or len(set(refs)) != len(refs)):
        raise ValueError('Attachments must be at most 20 distinct exact document ID@version references.')
    return refs


def message(data):
    if not isinstance(data,dict) or not {'submission_id','message'}<=set(data) or set(data)-{'submission_id','message','attachments'}:
        raise ValueError('Supply a stable submission_id, authorized message and optional pinned document attachments.')
    body=text(data['message'],'Message',MAX_INTAKE_MESSAGE_CHARS)
    if ('base64' in body.lower() or 'data:image/' in body.lower()) and re.search(r'[A-Za-z0-9+/]{4096,}={0,2}',body):
        raise ValueError('Upload binary evidence once through /api/projects/{slug}/documents/upload, then submit its exact document ID@version in attachments. Do not split base64 data into execution messages.')
    _attachment_refs(data)
    return text(data['submission_id'],'Submission identifier',100),body


def attachment_records(state,refs,project):
    from .documents import resolve
    from .workspace import safe_file
    records=[]
    for ref in refs:
        document,version=resolve(state,ref)
        safe_file(project,version['path'])
        records.append({'reference':ref,'title':document['title'],'bytes':version['size'],
            **{k:version[k] for k in ('path','sha256','filename')}})
    return records


def workshop_reply(runtime, slug, data):
    """Admit a saved Workshop message or reply with its verified project and files."""
    from . import workshop_waits
    from .workspace import event
    if not isinstance(data, dict) or set(data) != {'event_id', 'request_id', 'attachments'}:
        raise ValueError('Supply the exact Workshop reply event, request and pinned attachments.')
    sequence, request = data['event_id'], data['request_id']
    if type(sequence) is not int or not 0 < sequence <= 2**63 - 1:
        raise ValueError('Supply a valid Workshop reply event ID.')
    if not isinstance(request, str) or not re.fullmatch(workshop_waits.REQUEST_ID, request):
        raise ValueError('Supply a valid Workshop request ID.')
    refs = _attachment_refs(data)
    identity = 'workshop-event-' + str(sequence)

    def duplicate(state):
        old = state.get('workshop_replies', {}).get(identity)
        if old:
            if (old['request_id'], old['attachments']) != (request, refs):
                raise ValueError('This Workshop reply event was already saved with different evidence.')
            return deepcopy(old['receipt'])
        return None

    with runtime.lock:
        old_receipt = duplicate(runtime.workspace.state_snapshot(slug))
        if old_receipt:
            return old_receipt
        source = workshop_waits.read_reply(sequence)
        if (not source or source.get('kind') not in {'workshop_reply', 'workshop_message'} or source.get('seq') != sequence
                or source.get('request_id') != request or source.get('project_slug') != slug
                or source.get('status') not in workshop_waits.OUTSTANDING | workshop_waits.ACTIONABLE):
            raise ValueError('The authoritative Workshop reply does not match this project and request.')
        origin = source.get('origin')
        if not isinstance(origin, dict) or origin.get('project_slug') != slug:
            raise ValueError('The Workshop reply has a different originating project.')
        is_message = source['kind'] == 'workshop_message'
        title = text(source.get('title'), 'Workshop title', 300)
        body = text(source.get('message'), 'Workshop message', 24000)
        if is_message:
            if origin.get('task_id') != '':
                raise ValueError('A new Workshop message cannot name an originating FabSync task.')
            prompt = f'Workshop message — {title}\nWorkshop conversation: {request}\n\n{body}'
        else:
            prompt = (f'Workshop reply — {title}\nRequest: {request}\nOriginating FabSync task: '
                      + (origin.get('task_id') or 'not recorded') + '\nStatus: ' + source['status'] + '\n\n' + body)
        project = runtime.workspace.location(slug)

        def save(state):
            if receipt := duplicate(state):
                return receipt
            records = attachment_records(state, refs, project)
            expected = [(file['sha256'], file['size']) for file in source.get('files', [])]
            if [(record['sha256'], record['bytes']) for record in records] != expected:
                raise ValueError('The pinned attachments do not match the authoritative Workshop reply files.')
            prior = state.get('message_submissions', {}).get(identity)
            legacy_suffix = ('\n\nThis is an operator report. Assess the returned evidence, identify the owner '
                             'from the originating task, and coordinate the next work; queue or completion labels '
                             'alone do not prove physical results.')
            if prior and prior['message'] == prompt + legacy_suffix and prior.get('attachments', []) == refs:
                return deepcopy(prior['receipt'])
            actionable = is_message or source['status'] in workshop_waits.ACTIONABLE
            receipt = {'id': identity, 'status': 'recorded', 'request_id': request,
                       'meaning': 'Saved Workshop evidence; this receipt is not authorization or proof of execution.'}
            reply = {'request_id': request, 'project_slug': slug, 'origin': origin, 'prompt': prompt,
                     'attachments': refs, 'operator_status': source['status'], 'at': now(),
                     'status': 'pending' if actionable else 'informational', 'receipt': receipt}
            if is_message:
                reply['kind'] = 'workshop_message'
            version, acceptance = source.get('package_version'), source.get('package_acceptance')
            if type(version) is int and acceptance in {'pending', 'unrecorded', 'operator_accepted', 'rejected'}:
                reply.update(package_version=version, package_acceptance=acceptance,
                    prompt=f"Print package v{version} · {acceptance.replace('_', ' ')}\n\n" + prompt)
            state.setdefault('workshop_replies', {})[identity] = reply
            wait = state.get('workshop_owner_waits', {}).get(request)
            if actionable and wait and not is_message:
                wait.update(status='received', reply_id=identity)
            event(state, 'orchestrator', 'Workshop message saved' if is_message else 'Workshop reply saved',
                  title if is_message else title + ' · ' + source['status'])
            workshop_waits.reconcile_replies(state)
            return deepcopy(receipt)

        receipt = runtime.workspace.mutate(slug, save)
        runtime.communication_projects.add(slug)
        runtime._deliver_outcome_followups(slug)
        return receipt


def answers(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=32:raise ValueError('Supply one to32 authorized answers.')
    for row in rows:
        if not isinstance(row,dict) or not {'id','revision','answer'}<=set(row) or set(row)-{'id','revision','answer','event_occurred','action_receipt_id'}:
            raise ValueError('Supply exact request IDs, revisions and authorized answers.')
        if type(row['revision']) is not int or row['revision']<1:raise ValueError('Supply the current request revision.')
        if 'event_occurred' in row and type(row['event_occurred']) is not bool:raise ValueError('event_occurred must be boolean.')


def status(state,pool):
    slug=state['slug'];jobs=state.get('jobs',[])
    session=state.get('orchestrator_session_id')
    latest=next((j for j in reversed(jobs) if j.get('channel')=='orchestrator' and j.get('codex_turn_id')),None)
    return {'slug':slug,'observed_at':now(),'execution_authority':'FabSync application scheduler',
        'session_id':session,'native_execution_supported':False,
        'project_status':deepcopy(state.get('project_status')),
        'project_control':deepcopy(state.get('project_control')),
        'communication_control':deepcopy(state.get('communication_control')),
        'scheduler':{k:[deepcopy(r) for r in pool.get(k,[]) if r.get('project_slug')==slug] for k in ('running','queued')},
        'latest_recorded_execution':{k:deepcopy(latest.get(k)) for k in ('id','status','codex_turn_id','thread_id','runtime_instance','runtime_release')} if latest else None,
        'session_waits':[{'task_id':j['id'],'session_id':j.get('session_id'),
            'runtime_wait':deepcopy(j['runtime_wait']),'observation':observation_view(j)}
            for j in jobs if j.get('runtime_wait') and j['status'] in {'queued','held'}],
        'requests':[{k:deepcopy(q.get(k)) for k in ('id','headline','summary','request_revision','request_state','request_timing','request_when')}
                    for q in state.get('decisions',[]) if q.get('request_state','needs_input') in {'needs_input','submitted'}],
        'routes':{'message':'/api/projects/'+slug+'/intake/messages','answers':'/api/projects/'+slug+'/intake/answers',
                  'attachment_upload':'/api/projects/'+slug+'/documents/upload'},
        'attachments':'Upload binary evidence once; pass exact document ID@version strings in message.attachments. The scheduler receives paths and hashes, never embedded file bytes.',
        'meaning':'Submission receipts prove saved intake, not model execution. Read status through this API or Codex thread/read; do not resume or send native turns to an application-managed session.'}
