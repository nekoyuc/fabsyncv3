"""One owner-bound submission to the existing sender; never retry uncertain work."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

from . import platform_handoffs as ph, effort
from .workspace import now, identifier, event
from .ownership import token

PREPARE_FIELDS = {'task_id','message_path','message_sha256','attachments','effort_seconds',
                  'expected_scope_revision','expected_account_revision'}
SUBMIT_FIELDS = PREPARE_FIELDS | {'expected_submission_sha256','integration_reserve_seconds','dry_run'}


def submission_pin(packet, actor_id):
    # Observed remaining seconds change while an owner runs. Bind immutable
    # identity, scope, authority and exact input bytes; recheck elapsed separately.
    return token({'actor_task_id':actor_id, **{k:v for k,v in packet.items() if k not in
        {'remaining_seconds','integration_reserve_seconds','outcome_status','transmission_allowed','stop'}}})


def remaining_allowance(state, actor):
    account=state['effort_accounts'][ph.NATIVE_ACCOUNT]
    spent=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(actor['started_at'])).total_seconds())
    remaining=min(account['authorized_total_seconds'],actor.get('effort_limit_seconds',0))-actor.get('budget_used',0)-spent
    if 'turn_limit_seconds' in actor:
        remaining=min(remaining,actor['turn_limit_seconds']-actor.get('turn_used_seconds',0)-spent)
    return remaining


def _owner(state, actor_id, limit, reserve):
    actor=ph._actor(state,actor_id);row=state['outcomes'][ph.NATIVE_KEY]
    account=state.get('effort_accounts',{}).get(ph.NATIVE_ACCOUNT)
    root=ph._job(state,ph.NATIVE_ACCOUNT)
    if (actor.get('outcome_key')!=ph.NATIVE_KEY or actor.get('effort_account_id')!=ph.NATIVE_ACCOUNT
        or not account or effort.latest(state,account)['id']!=actor['id']):
        raise ValueError('Submission belongs only to the current native owner on its existing account.')
    if (row.get('status')!='active' or state.get('project_control',{}).get('last_action') in {'pause','stop'}
        or state.get('communication_control',{}).get('resume_required')):
        raise ValueError('Native validation is deferred, paused or awaiting reconciliation; the orchestrator must release it first.')
    if (actor.get('owner_label')!=root.get('owner_label') or row['owner']!=root.get('owner_label')
        or row.get('session_id')!=(root.get('thread_id') or root.get('session_id'))
        or (actor.get('thread_id') or actor.get('session_id'))!=row.get('session_id')):
        raise ValueError('Preserve the same registered owner and session.')
    from .outcomes import can_run
    can_run(state,row);effort.check_scope(state,account)
    from .delegation import missing
    if missing(state,ph.NATIVE_KEY,'validate-native-source'):
        raise ValueError('Accept the exact native source input contract before submitting this activity.')
    if actor.get('effort_account_revision')!=account['revision']:
        raise ValueError('The current owner predates the effort account revision.')
    if type(limit) is not int or type(reserve) is not int or limit<1 or reserve<1 or limit+reserve>remaining_allowance(state,actor):
        raise ValueError('External work plus a positive integration reserve must fit the same owner remaining allowance.')
    return actor


def carry_reservation(state, job, prior, account):
    """Charge a reserved remote interval once, discounting parent-time overlap.

    Historical elapsed records stay intact. A later same-account continuation
    carries any remaining reserved remote seconds, even if no receipt arrived.
    Unknown execution never refunds authority automatically.
    """
    if account['id']!=ph.NATIVE_ACCOUNT:return
    charged=list(prior.get('connector_reservations_charged',[]))
    saved=state.get('connector_submissions',{}).get(ph.REMOTE_TASK)
    if saved and saved['actor_task_id']==prior['id'] and saved['id'] not in charged:
        if not prior.get('finished_at'):raise ValueError('Settle the owner before carrying its remote reservation.')
        overlap=max(0,(datetime.fromisoformat(prior['finished_at'])-datetime.fromisoformat(saved['created_at'])).total_seconds())
        additional=max(0,saved['effort_seconds']-overlap)
        job['budget_used']=job.get('budget_used',0)+additional
        job['connector_reserved_seconds_carried']=additional
        charged.append(saved['id'])
    if charged:job['connector_reservations_charged']=charged


def route(state, project):
    ph._project(state)
    helper=ph._plain_file(project,ph.CONNECTOR+'remote_inbox.py')
    if hashlib.sha256(helper.read_bytes()).hexdigest()!=ph.HELPER_SHA256:
        raise ValueError('Registered connector helper changed; maintainer verification is required.')
    return {'tool':'fabsync_connector.submit_dispatch','installed':True,'dry_run_supported':True,
        'actor_policy':'Current native-photo-mac-validation owner, original account/session; orchestrator can preflight only.',
        'account_id':ph.NATIVE_ACCOUNT,'task_id':ph.REMOTE_TASK,'host':'booth6-mac','route':'operations',
        'helper_sha256':ph.HELPER_SHA256,'sender_entrypoint':'Registered sender submit via application-owned verified-byte runner',
        'scope_status':state['outcomes'][ph.NATIVE_KEY]['status'],
        'dispatch_created':False,'registered':False,'transmitted':False}


def _request_signature(data):
    return token({k:v for k,v in data.items() if k!='dry_run'})


def _validate(state, data, project):
    prepared=ph.connector_request(state,{'operation':'prepare','actor_task_id':data['actor_task_id'],
        **{k:data[k] for k in PREPARE_FIELDS}},project)
    if data['expected_submission_sha256']!=prepared['submission_sha256']:
        raise ValueError('Preparation context or input hashes changed; prepare again before submission.')
    return prepared


def validate_registration(state, data):
    """The existing sender callback rechecks scope/time before creating an envelope."""
    if data.get('task_id')!=ph.REMOTE_TASK:return
    record=state.get('connector_submissions',{}).get(ph.REMOTE_TASK)
    if not record or record['id']!=data.get('connector_submission_id') or record['state']!='submitting':
        raise ValueError('Use the owner-bound connector submission route for this task; never create a competing envelope.')
    _owner(state,record['actor_task_id'],record['effort_seconds'],record['integration_reserve_seconds'])
    if (data.get('outcome_key')!=ph.NATIVE_KEY or data.get('owner')!='booth6-mac/operations'
        or data.get('expected_scope_revision')!=record['scope_revision']
        or data.get('effort_limit_seconds')!=record['effort_seconds']
        or hashlib.sha256(data.get('instructions','').encode()).hexdigest()!=record['message_sha256']
        or [(r.get('kind'),r.get('target')) for r in data.get('references',[])]!=[('artifact',a['path']) for a in record['attachments']]):
        raise ValueError('Sender registration differs from the pinned owner submission.')


def send(project, payload):
    script=Path(__file__).resolve().parents[1]/'connector_sender.py'
    result=subprocess.run(['/usr/bin/python3','-I',str(script),'--project',str(Path(project).resolve())],
        input=json.dumps(payload),capture_output=True,text=True,timeout=35,
        env={'PATH':'/usr/bin:/bin','HOME':'/nonexistent'},cwd=str(script.parent))
    if result.returncode or len(result.stdout)>256*1024:
        raise RuntimeError('Sender did not return a bounded receipt; reconcile the existing task before any further action.')
    return json.loads(result.stdout)


def request(runtime, slug, data, *, sender=None):
    sender=sender or send
    if not isinstance(data,dict) or set(data)!=(SUBMIT_FIELDS|{'operation','actor_task_id'}) or data.get('operation')!='submit':
        raise ValueError('Provide the exact prepared submission, integration reserve and dry_run flag.')
    if type(data['dry_run']) is not bool:raise ValueError('dry_run must be an explicit boolean.')
    project=runtime.workspace.location(slug)
    with runtime.lock:
        state=runtime.workspace.snapshot(slug);ph._actor(state,data['actor_task_id'])
        saved=state.get('connector_submissions',{}).get(ph.REMOTE_TASK)
        if saved and not data['dry_run']:
            if saved['request_signature']!=_request_signature(data):
                raise ValueError('This remote task already has different submission intent; reconcile it, never resend.')
            return {**deepcopy(saved),'replayed':False,'sender_invoked':False}
        prepared=_validate(state,data,project)
        if data['dry_run']:
            blockers=[]
            try:_owner(state,data['actor_task_id'],data['effort_seconds'],data['integration_reserve_seconds'])
            except ValueError as exc:blockers.append(str(exc))
            return {'dry_run':True,'eligible':not blockers,'blockers':blockers,
                'submission_sha256':prepared['submission_sha256'],'registered':False,'transmitted':False,'sender_invoked':False}
        _owner(state,data['actor_task_id'],data['effort_seconds'],data['integration_reserve_seconds'])
        message=ph._plain_file(project,data['message_path']).read_bytes()
        if hashlib.sha256(message).hexdigest()!=data['message_sha256']:
            raise ValueError('Instructions changed before submission.')
        payload={'message':message.decode('utf-8'),'attachments':prepared['preparation']['attachments'],
                 'effort_seconds':data['effort_seconds']}
        def reserve(s):
            # Re-evaluate under the normal transaction; no owner/goal/grant edit.
            ph._actor(s,data['actor_task_id']);_owner(s,data['actor_task_id'],data['effort_seconds'],data['integration_reserve_seconds'])
            if s.get('connector_submissions',{}).get(ph.REMOTE_TASK) or s.get('external_owner_jobs',{}).get(ph.REMOTE_TASK):
                raise ValueError('A task/envelope already exists; reconcile receipts before any further submission.')
            record={'id':identifier(),'task_id':ph.REMOTE_TASK,'actor_task_id':data['actor_task_id'],
                'account_id':ph.NATIVE_ACCOUNT,'account_revision':data['expected_account_revision'],
                'scope_revision':data['expected_scope_revision'],'framework_revision':s['framework']['revision'],
                'request_signature':_request_signature(data),'submission_sha256':prepared['submission_sha256'],
                'message_sha256':data['message_sha256'],'attachments':prepared['preparation']['attachments'],
                'effort_seconds':data['effort_seconds'],'integration_reserve_seconds':data['integration_reserve_seconds'],
                'state':'submitting','created_at':now(),'registered':False,'transmitted':False}
            s.setdefault('connector_submissions',{})[ph.REMOTE_TASK]=record
            event(s,'orchestrator','Connector submission intent recorded','Existing native owner/account; one exact remote task; sender outcome requires receipt reconciliation.')
            return deepcopy(record)
        record=runtime.workspace.mutate(slug,reserve);payload['submission_id']=record['id']
    # Never hold the runtime lock here: the sender uses the existing app API to
    # register its exact envelope. No automatic retry or restart replay exists.
    receipt=None;error=None
    try:receipt=sender(project,payload)
    except Exception:error='Sender return is uncertain. Reconcile this exact task/envelope; no automatic resend is permitted.'
    with runtime.lock:
        def finish(s):
            stored=s['connector_submissions'][ph.REMOTE_TASK]
            envelope=s.get('external_owner_jobs',{}).get(ph.REMOTE_TASK)
            valid=(isinstance(receipt,dict) and receipt.get('task_id')==ph.REMOTE_TASK and envelope
                and receipt.get('assignment_token')==envelope['assignment_token']
                and receipt.get('mailbox_status') in {'pending','queued','running','completed','failed','blocked','needs_input'})
            stored.update(state='mailbox_accepted' if valid else 'unknown',finished_at=now(),
                registered=bool(envelope),transmitted=False,
                receipt=deepcopy(receipt) if valid else None,
                execution_confirmed=False,
                note='Mailbox acceptance is not a Mac queue receipt or execution proof.' if valid else (error or 'Malformed sender return; reconcile before any further action.'))
            return deepcopy(stored)
        return {**runtime.workspace.mutate(slug,finish),'sender_invoked':True}
