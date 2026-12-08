"""Recoverable pre-turn contention, without replacing an assignment or its writer."""
from datetime import datetime, timedelta,timezone
from copy import deepcopy

from ..app_server import AppServerError
from .workspace import now, event,text

MAX_ATTEMPTS = 12
OBSERVATION_MAX_AGE_SECONDS = 300


def observation_view(job):
    value=job.get('runtime_wait',{}).get('observation')
    if not value:return None
    result=deepcopy(value)
    age=(datetime.fromisoformat(now())-datetime.fromisoformat(value['observed_at'])).total_seconds()
    result.update(current=0<=age<=OBSERVATION_MAX_AGE_SECONDS,writer_release_verified=False)
    return result


def record_observation(state,data):
    """An administrator's attributed status report grants no execution authority."""
    fields={'id','task_id','expected_session_id','source','observed_at','status','latest_turn'}
    if not isinstance(data,dict) or set(data)!=fields:raise ValueError('Supply exact attributed runtime observation fields.')
    identity=text(data['id'],'Observation identifier',100)
    previous=state.get('session_runtime_observations',{}).get(identity)
    if previous:
        if previous['input']!=data:raise ValueError('This observation identifier was already used for different evidence.')
        return deepcopy(previous['record'])
    job=next((j for j in state['jobs'] if j['id']==data['task_id']),None)
    if not job or not waiting(job) or job['status'] not in {'queued','held'}:
        raise ValueError('Choose the existing assignment waiting for session access.')
    if data['expected_session_id']!=job.get('session_id') or data['expected_session_id']!=job['runtime_wait']['thread_id']:
        raise ValueError('The assignment session changed; inspect the current record.')
    if not isinstance(data['status'],str) or data['status'] not in {'active','idle','notLoaded','systemError','unknown'}:raise ValueError('Unknown reported runtime status.')
    source=text(data['source'],'Supported status source',500)
    def timestamp(value):
        try:parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        except (ValueError,TypeError,AttributeError):raise ValueError('Supply timezone-aware observation timestamps.') from None
        if parsed.tzinfo is None:raise ValueError('Supply timezone-aware observation timestamps.')
        return parsed.astimezone(timezone.utc)
    at=timestamp(data['observed_at'])
    if (at-datetime.fromisoformat(now())).total_seconds()>60:raise ValueError('The observation timestamp is in the future.')
    turn=data['latest_turn']
    if turn is not None:
        if not isinstance(turn,dict) or set(turn)!={'id','status','started_at','completed_at'}:
            raise ValueError('Supply the exact reported turn identity, status and timestamps, or null.')
        text(turn['id'],'Reported turn ID',120)
        if not isinstance(turn['status'],str) or turn['status'] not in {'inProgress','completed','failed','interrupted'}:raise ValueError('Unknown reported turn status.')
        for field in ('started_at','completed_at'):
            if turn[field] is not None and timestamp(turn[field])>at:raise ValueError('Reported turn activity is later than the observation.')
        if turn['started_at'] and turn['completed_at'] and timestamp(turn['started_at'])>timestamp(turn['completed_at']):
            raise ValueError('The reported turn ended before it started.')
    related=[j for j in state['jobs'] if (j.get('session_id') or j.get('thread_id'))==data['expected_session_id']]
    tracking='unknown'
    if turn:
        tracked=next((j for j in related if j.get('codex_turn_id')==turn['id']),None)
        tracking='recorded_application_turn' if tracked else 'unmatched_turn'
        # Older jobs lack turn IDs. Only classify outside execution when its
        # start is beyond all recorded task intervals, with no unsettled task.
        ended=[timestamp(j['finished_at']) for j in related if j.get('finished_at')]
        if (not tracked and turn['started_at'] and ended and timestamp(turn['started_at'])>max(ended)
                and not any(j.get('started_at') and not j.get('finished_at') or j.get('execution_unsettled') for j in related)):
            tracking='outside_recorded_application_execution'
    record={'id':identity,'task_id':job['id'],'session_id':data['expected_session_id'],
        'source':source,'observed_at':at.isoformat(),'recorded_at':now(),'status':data['status'],
        'latest_turn':deepcopy(turn),'turn_tracking':tracking,
        'evidence_kind':'administrator_report_of_supported_status','actor':'Administrator via supported observation API','writer_holder':'unknown',
        'writer_release_verified':False,'execution_authority_granted':False}
    state.setdefault('session_runtime_observations',{})[identity]={'input':deepcopy(data),'record':deepcopy(record)}
    current=job['runtime_wait'].get('observation')
    if current is None or timestamp(current['observed_at'])<=at:job['runtime_wait']['observation']=deepcopy(record)
    event(state,'orchestrator','Runtime status evidence recorded','Task '+job['id']+': reported '+data['status']+'. No release or retry performed.')
    return record


class ThreadWriterBusy(AppServerError):
    kind = 'runtime_writer_busy'

    def __init__(self, thread_id, message):
        self.thread_id = thread_id
        super().__init__(message)


def waiting(job):
    return job.get('runtime_wait', {}).get('state') in {'backoff', 'attention', 'retrying'}


def reason(job):
    wait = job.get('runtime_wait', {})
    if not waiting(job):return ''
    message = 'Another Codex runtime holds this owner’s session. No model turn has started; the same assignment and remaining effort are preserved.'
    observation=observation_view(job)
    if observation:
        message+=' '+('Reported current' if observation['current'] else 'Previously reported')+' conversation state: '+observation['status']+' at '+observation['observed_at']+'. Writer holder and release remain unverified.'
    if wait['state'] == 'attention':
        return message + ' Automatic retries are paused; runtime maintenance is needed before retrying access.'
    if wait.get('retry_at'):
        return message + ' Next access check: ' + wait['retry_at'] + '.'
    return message + ' Checking access again.'


def defer(state, job, error):
    """Only a typed error from thread/resume may enter this zero-model retry path."""
    if (not isinstance(error, ThreadWriterBusy) or not job.get('v3')
            or job.get('session_id') != error.thread_id or job.get('turn_started_at')
            or job.get('model_turn_started')):
        return False
    previous = job.get('runtime_wait', {})
    attempt = previous.get('attempts', 0) + 1
    exhausted = attempt >= MAX_ATTEMPTS
    at = now()
    wait = {**previous, 'kind': error.kind, 'state': 'attention' if exhausted else 'backoff',
            'framework_revision': previous.get('framework_revision', job.get('framework_revision')),
            'thread_id': error.thread_id, 'attempts': attempt,
            'total_attempts': previous.get('total_attempts', 0) + 1,
            'first_wait_at': previous.get('first_wait_at', at), 'last_attempt_at': at,
            'last_error': str(error)[:4000],
            'retry_at': None if exhausted else (datetime.fromisoformat(at) +
                timedelta(seconds=min(300, 15 * 2 ** min(attempt - 1, 5)))).isoformat()}
    # Startup time for a rejected resume is diagnostic time, not owner effort.
    setup = max(0, (datetime.fromisoformat(at) - datetime.fromisoformat(job['started_at'])).total_seconds()) if job.get('started_at') else 0
    wait['setup_seconds'] = previous.get('setup_seconds', 0) + setup
    paused=state.get('project_control',{}).get('last_action')=='pause'
    job.update(status='held' if paused else 'queued', runtime_wait=wait,
               communication_receipt={'state': 'runtime_wait', 'at': at, 'meaning': reason({'runtime_wait': wait})})
    if paused:job['held_at']=at
    for field in ('started_at', 'finished_at', 'error', 'error_kind', 'elapsed_seconds'):
        job.pop(field, None)
    if job.get('outcome_key'):
        state['outcomes'][job['outcome_key']]['status'] = 'ready'
    if attempt == 1 or exhausted:
        event(state, job['channel'], 'Waiting for owner session access' if not exhausted else 'Owner session access needs maintenance', reason(job))
    if exhausted:
        from .communications import attention
        notice = attention(state, 'runtime-writer:' + job['id'],
            'Task ' + job['id'] + ' cannot access its existing owner session ' + error.thread_id +
            ' after bounded startup retries. No model turn started. Preserve this assignment and effort account; '
            'reconcile the holding runtime, then use Retry session access on this same task. '
            'Independent work can continue. Do not replace the owner, force-unlock it or resend external work.')
        wait['notice_id']=notice['id']
        if notice.get('request_id'):wait['request_id']=notice['request_id']
    return True


def resolved(state, job):
    if not waiting(job):return
    job['runtime_wait'].update(state='resolved', resolved_at=now(), retry_at=None)
    notice = state.get('communication_alerts', {}).get('runtime-writer:' + job['id'])
    if notice and notice['status'] == 'open':
        notice.update(status='resolved', resolved_at=now())
        request = next((r for r in state['decisions'] if r['id'] == notice.get('request_id')), None)
        if request:
            request.update(status='answered', request_state='resolved', answered_at=now(),
                           answer='The same owner session became accessible and its model turn started after normal validation.')


def cancelled(state, job):
    if not waiting(job):return
    resolved(state,job)
    job['runtime_wait'].update(state='cancelled')
    identity=job['runtime_wait'].get('request_id')
    request=next((r for r in state['decisions'] if r['id']==identity),None)
    if request:
        request['answer']='The waiting assignment was cancelled. No session access retry or writer release is implied.'
