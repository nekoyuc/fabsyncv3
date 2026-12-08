"""Outcome scheduling with stable scopes, independent workflows and durable handoffs."""
from copy import deepcopy
from datetime import datetime
import json
import hashlib
from pathlib import Path
import threading

from .agents import AgentRuntime
from .workspace import channel, event, identifier, now, text, safe_file, status_fields
from . import outcomes, completion, communications

DEFAULT_MAX_WORK_SESSIONS=6
DEFAULT_MAX_PROJECT_SESSIONS=3


class FollowupChanged(ValueError):
    """A monitor hint changed before its canonical dispatch transaction."""


class OutcomeRuntime(AgentRuntime):
    def _remaining_allowance(self,job):
        maximum=getattr(self.provider,'timeout',10800)
        balance=job.get('effort_limit_seconds',maximum)-job.get('budget_used',0)
        remaining=min(maximum,balance)
        if 'restricted_cumulative_limit_seconds' in job:
            remaining=min(remaining,job['restricted_cumulative_limit_seconds']-job.get('budget_used',0))
        if 'turn_limit_seconds' in job:remaining=min(remaining,job['turn_limit_seconds']-job.get('turn_used_seconds',0))
        return remaining

    def __init__(self,workspace,provider=None,*,max_sessions=DEFAULT_MAX_WORK_SESSIONS,max_project_sessions=DEFAULT_MAX_PROJECT_SESSIONS):
        super().__init__(workspace,provider,max_sessions=max_sessions,max_project_sessions=max_project_sessions)
        self.communication_projects=set()
        self.communication_stop=threading.Event()
        self.communication_supervisor=threading.Thread(target=self._supervise_communications,daemon=True,name='fabsync-communication')
        self.communication_supervisor.start()

    def close(self):
        self.communication_stop.set()
        self.communication_supervisor.join(timeout=2)
        super().close()

    def _supervise_communications(self):
        while not self.communication_stop.wait(10):
            try:
                with self.lock:self._pump()
            except Exception as exc:self.communication_supervisor_error=str(exc)
            for slug in tuple(self.communication_projects):
                try:self.check_communications(slug)
                except Exception as exc:self.communication_supervisor_error=str(exc)  # Keep monitoring; durable records survive this check.

    def _defer_runtime_error(self,state,job,error):
        from .runtime_wait import defer
        return defer(state,job,error)

    def _queue_runtime_wait(self,slug,job):
        from .runtime_wait import waiting
        record=next(j for j in self.workspace.state_snapshot(slug)['jobs'] if j['id']==job['id'])
        if self.closed or record['status']!='queued' or not waiting(record):return
        stop=threading.Event()
        self.stops[record['id']]=stop
        self.pending.append((slug,record,stop))

    def _ready_to_dispatch(self,slug,job):
        from .runtime_wait import waiting
        # A later instruction must not overtake an owner's earlier waiting turn.
        if self._session_wait_predecessor(slug,job):return False
        if not waiting(job):return True
        wait=job['runtime_wait']
        if wait['state']=='attention' or (wait.get('retry_at') and wait['retry_at']>now()):return False
        state=self.workspace.state_snapshot(slug)
        return (state.get('project_control',{}).get('last_action') not in {'pause','stop'}
                and not state.get('communication_control',{}).get('resume_required'))

    def check_communications(self,slug,*,reads=None):
        reads=reads or self.workspace.read_pass(slug)
        state=reads.view('outcome_outbox','owner_returns','external_owner_jobs','workshop_replies',
                         'peer_dependency_notices','project_control','communication_control')
        pending=any(d['status']=='pending' and (d.get('communication_version') or d.get('return_message_ids')
                    or d.get('trigger')=='communication_repair') for d in state.get('outcome_outbox',[]))
        unassigned=any(m['status']=='pending' and not m.get('review_delivery_id') for m in state.get('owner_returns',{}).values())
        incoming = (state.get('project_control', {}).get('last_action') not in {'pause','stop'}
                    and not state.get('communication_control', {}).get('resume_required') and (
                        any(r['status'] == 'pending' for r in state.get('workshop_replies', {}).values())
                        or any(not n.get('delivery_id') and not n.get('superseded_by')
                               for n in state.get('peer_dependency_notices', {}).values())))
        if next(communications.overdue_jobs(state),None) is not None or pending or unassigned or incoming:
            with self.lock:
                def reconcile(s):
                    self._reconcile_owner_inputs(s)
                    communications.check_deadlines(s)
                    communications.reconcile(s)
                self.workspace.mutate(slug,reconcile)
                self._deliver_outcome_followups(slug)

    def external_owner_event(self,slug,data):
        with self.lock:
            def save(s):
                if data.get('operation')=='assign':
                    result=communications.external_assignment(s,data,self.workspace.location(slug))
                else:result=communications.external_event(s,data,self.workspace.location(slug))
                communications.reconcile(s)
                return result
            result=self.workspace.mutate(slug,save)
            self.communication_projects.add(slug)
            self._deliver_outcome_followups(slug)
            return result

    def _enqueue_job(self,state,job):
        from .coordination_inputs import enqueue
        return enqueue(state,job)
    def recover(self):
        """Never replay interrupted execution; committed queued instructions survive."""
        self.discussion.recover()
        for project in self.workspace.projects():
            if not project['available']:continue
            slug=project['slug']
            def recover(s):
                interrupted=False
                for j in s.get('guide_jobs',[]):
                    if j['status'] in {'queued','running','stopping'}:j.update(status='interrupted',finished_at=now(),error='Question interrupted by restart. Ask again when ready.')
                from .project_maps import retain_current
                retain_current(s)
                for j in s['jobs']:
                    if j['status'] in {'running','stopping'}:
                        interrupted=True
                        j.update(status='interrupted',finished_at=now(),error='The server restarted during this task. Inspect saved outputs before continuing.')
                        from .agent_activity import finish as finish_children
                        finish_children(j)
                        if j.get('outcome_key'):outcomes.get(s,j['outcome_key'])['status']='ready'
                if interrupted:
                    for queued in s['jobs']:
                        if queued['status']=='queued':queued.update(status='held',held_at=now(),restart_held=True)
                    s['communication_control']={'resume_required':True,'at':now()}
                    if self.workspace.v3:
                        s['v3_recovery']={'id':identifier(),'status':'checking_custody','at':now()}
                    else:
                        communications.attention(s,'restart:'+now(),'Local work was interrupted by server restart. External owners may still be active; reconcile their status before resuming.',interrupted=True)
                communications.record_returns(s)
                if not interrupted:
                    completion.reconcile(s)
                    communications.reconcile_bounded_round(s)
            self.workspace.mutate(slug,recover)
            s=self.workspace.state_snapshot(slug)
            for j in s['jobs']:
                if j['status']=='queued' and s.get('project_control',{}).get('last_action') not in {'pause','stop'} and not s.get('communication_control',{}).get('resume_required'):self._dispatch(slug,dict(j))
            self.communication_projects.add(slug)
            self._deliver_outcome_followups(slug)
            self.workspace.deliver_method_revisions(slug)

    def _reconcile_owner_inputs(self, state):
        if state.get('peer_dependency_notices'):
            from .peer_dependencies import reconcile
            reconcile(state, self.workspace.location(state['slug']))
        if state.get('workshop_replies'):
            from .workshop_waits import reconcile_replies
            reconcile_replies(state)

    def _queue_manager_review(self,state):
        communications.record_returns(state)
        self._reconcile_owner_inputs(state)
        completion.reconcile(state)
        communications.settle_linked(state)
        communications.reconcile(state)
        return None  # Only recorded checkpoint/next-action obligations are delivered.

    def _check_result_context(self,state,job):
        from .delegation import refresh_inputs
        refresh_inputs(state,self.workspace.location(state['slug']))
        completion.check_review_context(state,job)
        from .requirement_amendments import check_bindings
        check_bindings(state,job.get('requirement_tokens'))
        if job.get('outcome_key'):
            from .scope import check
            check(state,job,state['outcomes'][job['outcome_key']])
        if not job.get('outcome_key'):
            from .requirement_amendments import token
            job['coordination_delivery_context']={'framework_revision':state['framework']['revision'],
                'requirement_tokens':{r['id']:token(r) for r in state['requirements']}}

    def _run(self,slug,job,stop):
        budget=max(.01,self._remaining_allowance(job))
        soft=None
        review_after=job.get('effort_plan',{}).get('review_after_seconds',0)-job.get('budget_used',0)
        if 0<review_after<budget:
            def review_point():
                def record(s):
                    j=next(j for j in s['jobs'] if j['id']==job['id'])
                    if j['status']!='running':return
                    j['effort_review_point_at']=now()
                    event(s,j['channel'],'Effort review point reached',
                          'The owner may report a work-based estimate or useful partial result. The current funded hard limit is unchanged.')
                with self.lock:self.workspace.mutate(slug,record)
            soft=threading.Timer(review_after,review_point);soft.daemon=True;soft.start()
        def expire():
            def mark(s):
                j=next(j for j in s['jobs'] if j['id']==job['id'])
                if j['status']!='running':return False
                j.update(status='failed',finished_at=now(),hard_limit_reached=True,execution_unsettled=True,
                    error='The task reached its hard time limit. Stop was requested; execution exit is not yet confirmed. Saved files remain; inspect them and reconcile status before continuing.')
                from .agent_activity import finish as finish_children
                finish_children(j)
                if j.get('outcome_key'):outcomes.get(s,j['outcome_key'])['status']='blocked'
                event(s,j['channel'],'Task reached its hard limit',j['error'],'error')
                self._queue_manager_review(s)
                return True
            with self.lock:
                if self.workspace.mutate(slug,mark):
                    stop.set()
                    if not self.closed:self._deliver_outcome_followups(slug)
        watchdog=threading.Timer(budget,expire);watchdog.daemon=True;watchdog.start()
        try:super()._run(slug,job,stop)
        finally:
            watchdog.cancel()
            if soft:soft.cancel()
            def elapsed(s):
                j=next((j for j in s['jobs'] if j['id']==job['id']),None)
                if j and j.get('started_at') and j.get('finished_at'):
                    j['elapsed_seconds']=max(0,(datetime.fromisoformat(j['finished_at'])-datetime.fromisoformat(j['started_at'])).total_seconds())
                    j['execution_unsettled']=False
                    message=s.get('owner_returns',{}).get('return:'+j['id'])
                    if message:message['execution_unsettled']=False
                self._queue_manager_review(s)
            self.workspace.mutate(slug,elapsed)
            if not self.closed:self._deliver_outcome_followups(slug)

    def submit(self,slug,channel,prompt,*,model='',model_reason='',role='owner',depth=0,parent=None,
               trigger='chat',resumes_job_id=None,workstream_keys=None,outcome_key=None,delivery_id=None,continuation_of=None,
               saved_report_job_id=None,saved_report_sha256=None,on_completion=None,expected_scope_revision=None,
               review_for=None,checkpoint_repair=False,reconcile_outcome_keys=None,review_context=None,
               effort_limit_seconds=None,return_message_ids=None,budget_from_task_id=None,effort_plan=None,turn_limit_seconds=None,
               intake_submission_id=None,intake_attachments=None,context_failure_ids=None,expected_delivery_token=None,
               owner_milestone=False,completion_scope='outcome'):
        destination=channel
        from .workspace import channel as validate_channel
        channel=validate_channel(destination);prompt=text(prompt,'Message',64000)
        if completion_scope not in ('outcome', 'bounded_contribution'):
            raise ValueError('Choose outcome or bounded_contribution for the assignment completion scope.')
        if intake_submission_id is not None:
            intake_submission_id=text(intake_submission_id,'Submission identifier',100)
            if channel!='orchestrator' or outcome_key or trigger!='project_intake':
                raise ValueError('Project intake routes only authorized messages to the orchestrator queue.')
        on_completion=completion.policy(on_completion)
        if channel=='guide':return self.guide.submit(slug,prompt)
        if not outcome_key and workstream_keys:
            if len(workstream_keys)!=1:raise ValueError('Assign exactly one useful outcome to each owner session.')
            outcome_key=workstream_keys[0]
        if not outcome_key and on_completion['action']=='orchestrator_review':
            raise ValueError('Assign a completion checkpoint to a specific outcome-owner task.')
        if channel!='orchestrator' and not outcome_key:raise ValueError('Choose the outcome owner to receive this message.')
        if completion_scope == 'bounded_contribution' and (not outcome_key or on_completion['action'] != 'record_only'):
            raise ValueError('A bounded contribution belongs to an outcome owner and records its result locally.')
        with self.lock:
            if self.closed:raise ValueError('The server is shutting down; saved instructions remain.')
            def enqueue(s):
                if expected_delivery_token is not None:
                    current=next((d for d in s.get('outcome_outbox',[]) if d['id']==delivery_id),None)
                    existing=any(j.get('delivery_id')==delivery_id or delivery_id in j.get('delivery_ids',[]) for j in s['jobs'])
                    if (not current or current['status']!='pending'
                            or hashlib.sha256(json.dumps(current,sort_keys=True).encode()).hexdigest()!=expected_delivery_token
                            or current.get('retry_at') and datetime.fromisoformat(current['retry_at'])>datetime.fromisoformat(now())
                            or s.get('communication_control',{}).get('resume_required')
                            or s.get('project_control',{}).get('last_action')=='stop'
                            or any(j['status']=='stopping' for j in s['jobs'])
                            or not existing and sum(j['status'] in {'queued','running','held'} for j in s['jobs'])>=32):
                        raise FollowupChanged('The saved follow-up or dispatch conditions changed; re-read it on the next pass.')
                    if not existing and current.get('peer_dependency_notice_ids'):
                        from .peer_dependencies import delivery_status
                        if delivery_status(s, current, self.workspace.location(slug)) != 'ready':
                            raise FollowupChanged('The peer input or its recipient is no longer ready.')
                if intake_submission_id is not None:
                    previous=s.get('message_submissions',{}).get(intake_submission_id)
                    if previous:
                        if previous['message']!=prompt or previous.get('attachments',[])!=(intake_attachments or []):raise ValueError('This submission identifier was already used for a different message.')
                        return dict(next(j for j in s['jobs'] if j['id']==previous['receipt']['task_id'])),False
                if (delivery_id or outcome_key) and s.get('communication_control',{}).get('resume_required'):
                    raise ValueError('Coordination was interrupted. Resume coordination explicitly before delivering saved work.')
                if channel=='orchestrator' and not delivery_id and trigger in {'chat','project_start'}:
                    s.pop('communication_control',None)
                    communications.adopt_open_failures(s)
                    for notice in s.get('communication_alerts',{}).values():
                        if notice.get('status')=='open':
                            if notice.get('id','').startswith('runtime-writer:'):continue
                            notice.update(status='resolved',resolved_at=now())
                            request=next((d for d in s['decisions'] if d['id']==notice.get('request_id')),None)
                            if request:request.update(status='answered',request_state='resolved',answer='Explicit coordination restart requested.',answered_at=now())
                if s.get('is_example'):raise ValueError('This example is for browsing. Create your own project to run real work.')
                if delivery_id and s.get('project_control',{}).get('last_action')=='stop':raise ValueError('The project was explicitly stopped. Saved work needs fresh human direction before dispatch.')
                if delivery_id:
                    old=next((j for j in s['jobs'] if j.get('delivery_id')==delivery_id or delivery_id in j.get('delivery_ids',[])),None)
                    if old:return dict(old),False
                if any(j['status']=='stopping' for j in s['jobs']):raise ValueError('Wait for stopping tasks to exit. Saved follow-ups remain waiting.')
                if sum(j['status'] in {'queued','running','held'} for j in s['jobs'])>=32:raise ValueError('There are 32 pending tasks. Saved follow-ups wait for queue capacity.')
                row=outcomes.get(s,outcome_key) if outcome_key else None
                if row:outcomes.can_run(s,row)
                if row and expected_scope_revision is not None and expected_scope_revision!=row['scope_revision']:
                    raise ValueError('The assigned outcome scope changed before delivery. Review its saved instruction before continuing.')
                if review_for:completion.check_review_context(s,{'review_for':review_for,'review_context':review_context})
                paused=(s.get('project_control',{}).get('last_action')=='pause'
                    or intake_submission_id is not None and (s.get('project_control',{}).get('last_action')=='stop'
                        or s.get('communication_control',{}).get('resume_required')))
                identity=identifier();cwd=self.workspace.location(slug)/'artifacts'/('outcomes/'+row['key'] if row else 'coordination')
                cwd.mkdir(parents=True,exist_ok=True)
                job={'id':identity,'channel':channel,'role':'owner' if row else 'orchestrator',
                    'outcome_key':row['key'] if row else None,'workstream_keys':[row['key']] if row else [],
                    'owner_label':row['owner'] if row else 'Orchestrator','outcome_title':row['title'] if row else None,
                    'prompt':prompt,'status':'held' if paused else 'queued',
                    'created_at':now(),'model':model,'model_reason':model_reason,'depth':depth,'parent':parent,
                    'trigger':trigger,'v3':True,'delivery_id':delivery_id,'writable_directory':str(cwd),
                    'framework_revision':s['framework']['revision'],'outcome_scope_revision':row['scope_revision'] if row else None}
                job.update(execution_contract_version=1,on_completion=deepcopy(on_completion))
                if completion_scope == 'bounded_contribution':
                    job['completion_scope'] = completion_scope
                if row and (owner_milestone or completion.bounded_contribution(job) or trigger == 'decision_batch' and any(
                        prior.get('outcome_key') == row['key'] and prior.get('owner_milestone')
                        and prior.get('outcome_scope_revision') == row['scope_revision'] for prior in s['jobs'])):
                    job['owner_milestone'] = True
                if context_failure_ids:job['context_failure_ids']=deepcopy(context_failure_ids)
                if intake_attachments:
                    from .project_intake import attachment_records
                    job['input_attachments']=attachment_records(s,intake_attachments,self.workspace.location(slug))
                job.update(communication_version=1,communication_receipt={'state':'queued','at':now(),'delivery_id':delivery_id})
                if effort_limit_seconds is not None:
                    from .effort import account_maximum
                    if type(effort_limit_seconds) is not int or not 1<=effort_limit_seconds<=account_maximum(self.provider):
                        raise ValueError('Declare a positive cumulative effort limit within the configured account limit.')
                    job['effort_limit_seconds']=effort_limit_seconds
                if turn_limit_seconds is not None:
                    if type(turn_limit_seconds) is not int or not 1<=turn_limit_seconds<=getattr(self.provider,'timeout',10800):
                        raise ValueError('Declare a positive turn limit within the configured model-turn limit.')
                    job.update(turn_limit_seconds=turn_limit_seconds,turn_limit_source='assignment')
                if return_message_ids:job['return_message_ids']=list(return_message_ids)
                if budget_from_task_id:
                    prior=next((j for j in s['jobs'] if j['id']==budget_from_task_id),None)
                    if not prior or prior.get('outcome_key')!=outcome_key or prior['status'] in communications.LIVE:
                        raise ValueError('Continue an ended assignment of this same owner, without competing execution.')
                    if not prior.get('effort_limit_seconds'):
                        raise ValueError('The earlier allowance was not structured. Reconcile the actual remaining authorization explicitly.')
                    from .ownership import boundary
                    if prior.get('outcome_scope_revision')!=row['scope_revision'] or prior.get('assigned_boundary')!=boundary(row):
                        raise ValueError('Reassess the changed boundary before carrying an earlier allowance.')
                    spent=max(0,(datetime.fromisoformat(prior['finished_at'])-datetime.fromisoformat(prior['started_at'])).total_seconds()) if prior.get('started_at') else 0
                    job.update(budget_from_task_id=prior['id'],effort_limit_seconds=prior['effort_limit_seconds'],
                        budget_used=prior.get('budget_used',0)+spent)
                    from .effort import carry
                    carry(s,job,prior)
                if row:
                    from .ownership import boundary
                    job['assigned_boundary']=boundary(row)
                    from .scope import binding
                    job['scope_binding']=binding(s,row)
                    from .requirement_amendments import bindings
                    job['requirement_tokens']=bindings(s,row)
                if review_for:job.update(review_for=review_for,checkpoint_repair=checkpoint_repair)
                if review_context:job['review_context']=deepcopy(review_context)
                if reconcile_outcome_keys:job['reconcile_outcome_keys']=list(reconcile_outcome_keys)
                if paused:job['held_at']=now()
                if resumes_job_id:
                    original=next((j for j in s['jobs'] if j['id']==resumes_job_id),None)
                    if not original:raise ValueError('Previous task not found.')
                    job['resumes_job_id']=resumes_job_id;original['recovery_job_id']=identity
                if saved_report_job_id:
                    job.update(saved_report_job_id=saved_report_job_id,saved_report_sha256=saved_report_sha256)
                if continuation_of:
                    previous=next(j for j in s['jobs'] if j['id']==continuation_of)
                    used=(datetime.fromisoformat(previous.get('finished_at') or now())-datetime.fromisoformat(previous['started_at'])).total_seconds()
                    job.update(continuation_of=continuation_of,continuation_count=previous.get('continuation_count',0)+1,
                        root_started_at=previous.get('root_started_at') or previous['started_at'],budget_used=previous.get('budget_used',0)+max(0,used))
                    if 'effort_limit_seconds' in previous:job['effort_limit_seconds']=previous['effort_limit_seconds']
                    if 'turn_limit_seconds' in previous:
                        job.update(turn_limit_seconds=previous['turn_limit_seconds'],turn_used_seconds=previous.get('turn_used_seconds',0)+max(0,used),
                                   turn_limit_source=previous.get('turn_limit_source','historical_assignment'))
                    from .effort import carry
                    carry(s,job,previous)
                    if previous.get('owner_milestone'):
                        job['owner_milestone'] = True
                    if trigger == 'local_continuation' and completion.bounded_contribution(previous):
                        job['completion_scope'] = 'bounded_contribution'
                if effort_plan is not None:
                    if budget_from_task_id or continuation_of:raise ValueError('A continuation retains its effort policy; revise the account explicitly instead of replacing it.')
                    from .effort import initialize,account_maximum
                    initialize(s,job,effort_plan,account_maximum(self.provider))
                if job.get('restricted_stage')=='estimate_only':
                    from .platform_handoffs import ESTIMATE_INSTRUCTIONS
                    job['prompt']=ESTIMATE_INSTRUCTIONS+job['prompt']
                    job['on_completion']={'action':'orchestrator_review','reason':'Review the authorized same-owner estimate before any implementation funding.','boundary':'authority_change'}
                job=self._enqueue_job(s,job)
                if intake_submission_id is not None:
                    job['intake_submission_id']=intake_submission_id
                    s.setdefault('message_submissions',{})[intake_submission_id]={'message':prompt,'attachments':deepcopy(intake_attachments or []),'receipt':{
                        'id':intake_submission_id,'task_id':job['id'],'status':job['status'],
                        'accepted_at':job['created_at'],'meaning':'Saved for scheduler processing; not proof of model execution.'}}
                elif not paused:s['project_control']={'last_action':'message','at':now()}
                s['chats'][channel].append({'id':identifier(),'role':'assignment' if delivery_id else 'human',
                    'text':prompt,'at':now(),'job_id':job['id'],'outcome_key':outcome_key,'recipient':job['owner_label']})
                event(s,channel,'Outcome work assigned' if row else 'Coordination requested',prompt,'assignment')
                return dict(job),True
            job,created=self.workspace.mutate(slug,enqueue)
            self.communication_projects.add(slug)
            if created and job['status']=='queued':self._dispatch(slug,job)
            return job

    def intake_message(self,slug,data):
        from .project_intake import message
        identity,prompt=message(data)
        with self.lock:
            self.submit(slug,'orchestrator',prompt,trigger='project_intake',intake_submission_id=identity,
                        intake_attachments=data.get('attachments',[]))
            return deepcopy(self.workspace.state_snapshot(slug)['message_submissions'][identity]['receipt'])

    def record_runtime_observation(self,slug,data):
        from .runtime_wait import record_observation
        with self.lock:
            record=self.workspace.mutate(slug,lambda s:record_observation(s,data))
            current=next(j for j in self.workspace.state_snapshot(slug)['jobs'] if j['id']==record['task_id'])
            for project,job,stop in self.pending:
                if project==slug and job['id']==current['id']:job['runtime_wait']=deepcopy(current['runtime_wait'])
            return record

    def _prepare_outcome(self,state,job):
        # File notifications and requirement reviews use established v1 enqueue paths.
        # Normalize them here so every executable owner job has the same scope/contract.
        job['v3']=True
        from .effort import account_maximum
        job.update(max_account_effort_seconds=account_maximum(self.provider),model_turn_limit_seconds=getattr(self.provider,'timeout',10800))
        from .runtime_wait import waiting
        if waiting(job):
            wait=job['runtime_wait']
            if not job.get('outcome_key') and wait['framework_revision']!=state['framework']['revision']:
                raise ValueError('The framework changed while session access was waiting. Reassess the saved assignment before continuing.')
            current=state['outcomes'].get(job.get('outcome_key'),{}).get('session_id') if job.get('outcome_key') else state.get('orchestrator_session_id')
            if current!=wait['thread_id']:
                raise ValueError('The owner session changed while access was waiting. Reconcile ownership before continuing.')
            wait.update(state='retrying',retry_at=None)
        job.setdefault('delegation_contract_version',2)
        from .delegation import refresh_inputs
        refresh_inputs(state,self.workspace.location(state['slug']))
        if not job.get('writable_directory'):
            directory=self.workspace.location(state['slug'])/'artifacts/coordination'
            directory.mkdir(parents=True,exist_ok=True);job['writable_directory']=str(directory)
        job.setdefault('owner_label','Orchestrator')
        # Held/legacy application jobs default to local completion; no prose guessing.
        job.setdefault('on_completion',completion.policy())
        job.setdefault('communication_version',1)
        job['communication_receipt']={'state':'context_checked','at':now(),'meaning':'The application validated the context; model start is recorded separately by turn_started_at.'}
        communications.prepare(state,job)
        completion.check_review_context(state,job)
        if job.get('saved_report_job_id'):
            source=next(j for j in state['jobs'] if j['id']==job['saved_report_job_id'])
            if source['status']!='failed':
                raise ValueError('The saved report needs reassessment against the changed framework; its original is retained.')
            from .scope import check
            check(state,source,state.get('outcomes',{}).get(job.get('outcome_key')))
            if source.get('outcome_key')!=job.get('outcome_key') or source['channel']!=job['channel']:
                raise ValueError('The saved report belongs to a different owner.')
            if job.get('outcome_key') and source.get('outcome_scope_revision')!=outcomes.get(state,job['outcome_key'])['scope_revision']:
                raise ValueError('The outcome scope changed after this saved report. Reassess it before continuing.')
            from .requirement_amendments import changed_since
            if changed_since(state,source):raise ValueError('The linked requirements changed after this saved report. Reassess saved work before continuing.')
        row=outcomes.get(state,job['outcome_key']) if job.get('outcome_key') else None
        if row:
            if completion.bounded_contribution(job) and job.get('restricted_stage')=='estimate_only':
                raise ValueError('Keep the required effort estimate review before assigning a bounded contribution.')
            if job.get('trigger') == 'peer_dependency':
                from .peer_dependencies import check_running_delivery
                check_running_delivery(state, job, self.workspace.location(state['slug']))
            outcomes.can_run(state,row)
            from .ownership import boundary
            if job.get('assigned_boundary') is not None and job['assigned_boundary']!=boundary(row):
                raise ValueError('The assigned boundary changed after this instruction; reassess it before continuing.')
            job['assigned_boundary']=boundary(row)
            from .scope import check
            job['scope_binding']=check(state,job,row)
            from .requirement_amendments import check_bindings,bindings,changed_since
            if changed_since(state,job):raise ValueError('The linked requirement scope changed after this instruction. Reassess it before continuing.')
            check_bindings(state,job.get('requirement_tokens'))
            job['requirement_tokens']=bindings(state,row)
            if job.get('outcome_scope_revision')!=row['scope_revision']:
                raise ValueError('This queued instruction predates the current outcome scope. Review it before continuing.')
            job['outcome_scope_revision']=row['scope_revision'];job['session_id']=row.get('session_id')
            if not completion.bounded_contribution(job):row['status']='active'
        else:
            from .requirement_amendments import token
            job['session_id']=state.get('orchestrator_session_id')
            job['coordination_requirement_tokens']={r['id']:token(r) for r in state['requirements']}
        maximum=max(0,self._remaining_allowance(job))
        job['task_time_limit']=maximum
        if maximum<=0:raise ValueError('The original task exhausted its hard limit. Review saved work before an explicit fresh continuation.')

    def _produce_result(self,state,job,emit,stop):
        if not job.get('saved_report_job_id'):return super()._produce_result(state,job,emit,stop)
        path=safe_file(self.workspace.location(state['slug']),
            'artifacts/webui/reports/'+job['saved_report_job_id']+'.json')
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=job['saved_report_sha256']:
            raise ValueError('The saved report changed after recovery was requested; inspect its original before retrying.')
        emit('phase',{'replayed_report_job_id':job['saved_report_job_id'],'model_turn_started':False})
        return json.loads(data)

    def _after_outcome_result(self,state,result,job,blocked=False,previous_scopes=None):
        identity=job.get('outcome_key')
        record=next(j for j in state['jobs'] if j['id']==job['id'])
        if blocked and not identity:
            # Atomic delivery retained the original error; no proposed outcome was installed.
            return
        if not identity and job.get('coordination_requirement_tokens') is not None:
            from .coordination import workstream_changes
            from .requirement_amendments import check_bindings
            affected={r for w in workstream_changes(result) for r in w.get('requirement_ids',[])}
            for assignment in result.get('assignments',[]):
                for key in assignment.get('workstream_keys',[]):
                    affected.update(outcomes.get(state,key).get('requirement_ids',[]))
            if result.get('coordination_disposition'):
                if job.get('framework_revision')!=job['coordination_delivery_context']['framework_revision']:raise ValueError('The project framework changed before its next disposition was saved.')
                affected.update(job['coordination_requirement_tokens'])
            current=job['coordination_delivery_context']['requirement_tokens']
            if any(current.get(k)!=v for k,v in job['coordination_requirement_tokens'].items() if k in affected):
                raise ValueError('The affected requirement scope changed before coordination delivery. Reassess current records.')
        # Attach requests to their actual owner using their outcome identity.
        for message in state['chats'][job['channel']]:
            if message.get('job_id')==job['id']:message.update(outcome_key=identity,recipient=job.get('owner_label'))
        if not blocked:
            from .effort import review as review_effort
            review_effort(state,result,record,self.workspace.location(state['slug']))
            from .delegation import apply as review_delegation, accept_dependencies
            review_delegation(state,result,record,self.workspace.location(state['slug']))
            if result.get('delegation_review') is None:
                accept_dependencies(state,result.get('dependency_acceptances',[]),record,self.workspace.location(state['slug']))
        if identity:
            try:outcomes.report(state,result,job,self.workspace.location(state['slug']))
            except ValueError as exc:
                if job.get('v3') and job.get('execution_contract_version')==3:raise
                record['outcome_delivery_error']=str(exc);record['saved_outcome_update']=deepcopy(result.get('outcome_update'))
                outcomes.get(state,identity)['status']='ready'
                event(state,job['channel'],'Saved outcome report needs review',str(exc),'error')
                return
            if not blocked:
                from .peer_dependencies import apply as apply_peer_inputs
                apply_peer_inputs(state, result.get('dependency_shares', []), result.get('dependency_requests', []),
                                  record, self.workspace.location(state['slug']))
                if result.get('workshop_owner_waits'):
                    from .workshop_waits import register_owner_wait
                    for wait in result['workshop_owner_waits']:
                        register_owner_wait(state, record, wait)
        for info in result.get('information_reviews',[]):
            state.setdefault('information_reviews',[]).append({**deepcopy(info),'id':identifier(),'at':now(),
                'job_id':job['id'],'outcome_key':identity,'mode':'information','source':job.get('owner_label','Orchestrator')})
        if blocked:
            completion.finish_review(state,result,record)
            return
        from .requirement_amendments import propose
        for amendment in result.get('requirement_amendments',[]):
            propose(state,amendment,self.workspace.location(state['slug']),actor=record.get('owner_label','Orchestrator'),
                job_id=job['id'],outcome_key=identity)
        from .ownership import propose as propose_goal, runnable
        for amendment in result.get('outcome_amendments',[]):
            propose_goal(state,amendment,record,self.workspace.location(state['slug']))
        if identity:
            record['completion_result']={**deepcopy(result['outcome_update']),
                'coordination_issue':deepcopy(result.get('coordination_issue'))}
            if result.get('effort_request') is not None:
                if result['outcome_update'].get('goal_attainment')!='progress':
                    raise ValueError('An effort request reports unfinished progress, not goal achievement or infeasibility.')
                from .effort import request as request_effort
                request_effort(state,result['effort_request'],record,self.workspace.location(state['slug']))
        for a in result['assignments']:
            keys=a.get('workstream_keys',[])
            if len(keys)!=1:raise ValueError('Every assignment needs exactly one established outcome key.')
            target=outcomes.get(state,keys[0])
            expected=a.get('expected_scope_revision')
            from .coordination import workstream_changes
            planned=next((w for w in workstream_changes(result) if w['key']==keys[0]),None)
            updated_here=type(expected) is int and (previous_scopes or {}).get(keys[0],0)==expected and planned is not None and planned.get('expected_scope_revision')==expected and target['scope_revision']==expected+1
            if expected!=target['scope_revision'] and not updated_here:
                raise ValueError('The assigned outcome changed. Review the current scope revision before dispatching it.')
            if a.get('owner_milestone'):
                active = any(j.get('outcome_key') == target['key'] and j['status'] in communications.LIVE
                             for j in state['jobs'])
                continuing_locally = any(d.get('outcome_key') == target['key'] and d['trigger'] == 'local_continuation'
                                         and d['status'] == 'pending' for d in state.get('outcome_outbox', []))
                if active or continuing_locally:
                    raise ValueError('The assigned owner has active work. Let it continue and coordinate only the affected issue.')
            if updated_here:record.setdefault('assignment_scope_bindings',[]).append({'outcome_key':keys[0],'from_revision':expected,'to_revision':target['scope_revision']})
            delivery=outcomes.stage(state,a['task'],outcome_key=keys[0],model=a['model'],model_reason=a['model_reason'],parent=job['id'],
                on_completion=completion.policy(a.get('on_completion')),expected_scope_revision=target['scope_revision'])
            if a.get('owner_milestone'):
                delivery['owner_milestone'] = True
            if completion.bounded_contribution(a):
                delivery['completion_scope'] = 'bounded_contribution'
            delivery['communication_version']=1
            if a.get('effort_limit_seconds'):delivery['effort_limit_seconds']=a['effort_limit_seconds']
            if a.get('turn_limit_seconds') is not None:delivery['turn_limit_seconds']=a['turn_limit_seconds']
            if a.get('continues_task_id'):delivery['budget_from_task_id']=a['continues_task_id']
            if a.get('effort_plan') is not None:delivery['effort_plan']=deepcopy(a['effort_plan'])
        for assignment in result.get('external_owner_assignments',[]):
            if identity:raise ValueError('Only the orchestrator registers external owner assignments.')
            communications.external_assignment(state,assignment,self.workspace.location(state['slug']))
        issue=result.get('coordination_issue')
        checkpoint=identity and record.get('on_completion',{}).get('action')=='orchestrator_review'
        row=outcomes.get(state,identity) if identity else None
        bounded=completion.bounded_contribution(record)
        contribution_complete=bounded and result['status']=='complete' and not result.get('continue_work')
        uses_workflow=(not contribution_complete and result.get('workflow_update') if bounded
                       else row and row.get('goal_attainment')=='progress')
        local_ready=bool(row and uses_workflow and runnable(row,state))
        continuing=bool(identity and not result.get('effort_request') and (result.get('continue_work') or local_ready))
        if record.get('restricted_stage')=='estimate_only':continuing=False
        if identity and record.get('owner_milestone') and record.get('restricted_stage')!='estimate_only':
            if issue:
                from .contracts import identifier as activity_identifier
                from .reviews import validate_references
                activity = activity_identifier(issue.get('activity_key'), 'Affected activity')
                recipient = text(issue.get('recipient'), 'Responsible recipient', 500)
                decision = text(issue.get('decision_or_input'), 'Specific decision or input', 4000)
                validate_references(issue.get('references', []))
                if activity != 'outcome' and not any(
                        a['key'] == activity and a['status'] == 'blocked' for a in row.get('workflow', {}).get('activities', [])):
                    raise ValueError('Record the affected workflow activity as blocked and keep independent activities runnable.')
                issue = {**issue, 'activity_key': activity, 'recipient': recipient, 'decision_or_input': decision}
                if record.get('completion_result') is not None:
                    record['completion_result']['coordination_issue'] = deepcopy(issue)
            has_next_action = continuing and (bounded or row['status'] not in {'waiting','blocked','complete'})
            if ((row.get('goal_attainment') == 'progress' or bounded) and not contribution_complete and not has_next_action
                    and not (issue or result.get('effort_request') or completion._owned_wait(state, row))):
                raise ValueError('The assigned result is still in progress. Use continue or a runnable activity, record its specific wait, or report the decision or failure that needs help.')
        milestone_achieved = (record.get('owner_milestone')
                              and (record.get('completion_result') or {}).get('goal_attainment') == 'achieved')
        if identity and issue and not milestone_achieved and not record.get('effort_review_delivery_id') and not (record.get('goal_amendment_ids') and issue.get('kind') in {'scope_change','checkpoint'}):
            allowed={'missing_dependency','conflicting_evidence','shared_resource','scope_change','checkpoint','authority_change','failure'}
            if issue.get('kind') not in allowed:raise ValueError('Use a concrete coordination reason.')
            message=text(issue.get('summary'),'Coordination issue')
            if record.get('owner_milestone'):
                prompt = ('Assess the specific owner escalation. Address only the affected activity and preserve independent owner work.\n'
                          + json.dumps({'owner': identity, 'task_id': record['id'], **issue}, ensure_ascii=False))
                outcomes.stage(state, prompt, parent=job['id'], trigger='outcome_issue',
                               identity='issue-'+outcomes.issue_key(identity,issue))
            elif checkpoint and not continuing:completion.stage_checkpoint(state,record)
            else:outcomes.stage(state,'Assess this meaningful outcome-level issue and coordinate only affected work.\n'+message,
                    parent=job['id'],trigger='outcome_issue',identity='issue-'+outcomes.issue_key(identity,issue))
        if continuing:
            if bounded or row['status'] not in {'waiting','blocked','complete'}:
                prompt=result.get('continuation_prompt') or ('Continue your own workflow toward the unchanged assigned goal. '
                    'Inspect the latest workflow and saved evidence. Work on ready independent activities: '+
                    ', '.join(a['key'] for a in runnable(row,state))+'. Preserve the original authority, constraints and cumulative effort budget. '
                    'Resolve routine implementation issues locally; do not repeat completed work.')
                item=outcomes.stage(state,text(prompt,'Remaining authorized work'),
                    outcome_key=identity,model=record.get('model',''),parent=job['id'],trigger='local_continuation',
                    on_completion=record.get('on_completion'),expected_scope_revision=row['scope_revision'])
                if item.get('outcome_key')==identity:item['continuation_of']=job['id']
                record['continuation_delivery_id']=item['id']
        completion.finish_review(state,result,record)
        completion.disposition_returns(state,result.get('handoff_dispositions',[]),record,self.workspace.location(state['slug']))
        communications.settle_linked(state)
        try:
            if result.get('coordination_disposition'):
                from .requirement_amendments import references
                references(state,result['coordination_disposition']['references'],self.workspace.location(state['slug']))
            communications.finish(state,result,record)
        except (ValueError,OSError) as exc:
            if job.get('v3') and job.get('execution_contract_version')==3:raise
            record['communication_error']=str(exc)
            communications.attention(state,'disposition:'+record['id'],'The next project disposition could not be validated: '+str(exc))

    def _deliver_outcome_followups(self,slug):
        with self.lock:
            from .delivery_readiness import prioritize_deliveries
            reads=self.workspace.read_pass(slug)
            state=reads.view('outcome_outbox','coordination_plan','communication_control','project_control',job_fields=('id','status'))
            if (state.get('communication_control',{}).get('resume_required')
                    or state.get('project_control',{}).get('last_action')=='stop'
                    or any(j['status']=='stopping' for j in state['jobs'])):return
            for delivery in prioritize_deliveries(state.get('coordination_plan',{}), state.get('outcome_outbox',[])):
                if delivery['status']!='pending':continue
                current=reads.view('outcomes','outcome_outbox','communication_control','project_control',job_fields=('id','status'))
                if (current.get('communication_control',{}).get('resume_required') or current.get('project_control',{}).get('last_action')=='stop'
                        or any(j['status']=='stopping' for j in current['jobs'])):return
                delivery=next((d for d in current.get('outcome_outbox',[]) if d['id']==delivery['id']),None)
                if not delivery or delivery['status']!='pending':continue
                if delivery.get('retry_at') and datetime.fromisoformat(delivery['retry_at'])>datetime.fromisoformat(now()):continue
                if sum(j['status'] in {'queued','running','held'} for j in current['jobs'])>=32:break
                delivery_token=hashlib.sha256(json.dumps(delivery,sort_keys=True).encode()).hexdigest()
                try:
                    row=current.get('outcomes',{}).get(delivery['outcome_key'])
                    job=self.submit(slug,'owner' if row else 'orchestrator',delivery['prompt'],
                        outcome_key=delivery['outcome_key'],model=delivery['model'],model_reason=delivery['model_reason'],
                        parent=delivery['parent'],depth=1,trigger=delivery['trigger'],delivery_id=delivery['id'],
                        continuation_of=delivery.get('continuation_of'),on_completion=delivery.get('on_completion'),
                        expected_scope_revision=delivery.get('expected_scope_revision'),review_for=delivery.get('review_for'),
                        checkpoint_repair=delivery.get('checkpoint_repair',False),reconcile_outcome_keys=delivery.get('reconcile_outcome_keys'),
                        review_context=delivery.get('review_context'),resumes_job_id=delivery.get('resumes_job_id'),
                        context_failure_ids=delivery.get('context_failure_ids'),
                        effort_limit_seconds=delivery.get('effort_limit_seconds'),return_message_ids=delivery.get('return_message_ids'),
                        budget_from_task_id=delivery.get('budget_from_task_id'),effort_plan=delivery.get('effort_plan'),
                        intake_attachments=delivery.get('intake_attachments'),
                        turn_limit_seconds=delivery.get('turn_limit_seconds'),
                        owner_milestone=delivery.get('owner_milestone',False),
                        completion_scope=delivery.get('completion_scope','outcome'),
                        expected_delivery_token=delivery_token)
                except FollowupChanged:
                    continue
                except (ValueError,OSError) as exc:
                    message=str(exc)
                    def failed(s):
                        d=next((d for d in s['outcome_outbox'] if d['id']==delivery['id']),None)
                        if not d or d['status']!='pending' or hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()!=delivery_token:return
                        if d.get('error')!=message:event(s,'orchestrator','Saved follow-up is waiting',message,'error')
                        d['error']=message
                        if d.get('communication_version') or d.get('return_message_ids') or d.get('trigger')=='communication_repair':
                            d['delivery_attempts']=d.get('delivery_attempts',0)+1
                            from datetime import timedelta
                            d['retry_at']=(datetime.fromisoformat(now())+timedelta(seconds=min(300,10*2**min(d['delivery_attempts']-1,5)))).isoformat()
                            if isinstance(exc,ValueError):
                                d.update(status='rejected',rejected_at=now())
                                if d.get('outcome_key'):
                                    communications.publish(s,'rejected:'+d['id'],task_id=d['id'],outcome_key=d['outcome_key'],
                                        owner='Application dispatch',terminal_state='rejected',summary='The assignment was not accepted for execution.',
                                        error=message,references=[])
                                else:communications.attention(s,'dispatch:'+d['id'],'Coordination delivery was rejected: '+message)
                            communications.reconcile(s)
                    self.workspace.mutate(slug,failed)
                else:
                    def delivered(s):
                        d=next((d for d in s['outcome_outbox'] if d['id']==delivery['id']),None)
                        if d and d['status']=='pending' and hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()==delivery_token:
                            d.update(status='delivered',job_id=job['id'],error='')
                    self.workspace.mutate(slug,delivered)

    def answer_decisions(self,slug,answers,request_id,*,preserve_control=False):
        request_id=text(request_id,'Submission identifier',100)
        if not isinstance(answers,list) or not 1<=len(answers)<=32:raise ValueError('Answer one or more requests; the others can stay open.')
        with self.lock:
            receipt=self.workspace.mutate(slug,lambda s:self._save_answers(s,answers,request_id,preserve_control=preserve_control))
            self._deliver_outcome_followups(slug)
            return receipt

    def _save_answers(self,s,answers,request_id,*,preserve_control=False):
        from .requests import record_response
        previous=s.setdefault('answer_submissions',{}).get(request_id)
        signature=json.dumps(answers,sort_keys=True)
        if previous:
            if previous['signature']!=signature:raise ValueError('This submission identifier was already used for different answers.')
            return previous['receipt']
        routes={};seen=set()
        for a in answers:
            if not isinstance(a,dict) or a.get('id') in seen:raise ValueError('Each request must appear exactly once.')
            seen.add(a.get('id'));r=next((d for d in s['decisions'] if d['id']==a.get('id')),None)
            if not r:raise ValueError('The request is unavailable.')
            if r.get('goal_amendment_id'):
                raise ValueError('Review the exact goal-amendment proposal using its Accept or Dismiss decision form; a chat answer does not change the goal.')
            verified=None
            if a.get('action_receipt_id'):
                from .administrative_actions import verify_receipt
                verified=verify_receipt(s,r,a['action_receipt_id'])
            if r.get('administrative_action_id') and verified is None and str(a.get('answer','')).lower().startswith(('applied','approved and applied')):
                raise ValueError('Apply the reviewed action first; an Applied text response requires its verified receipt.')
            route=r.get('outcome_key') if not r.get('review_target') else None
            occurred=a.get('event_occurred',True)
            record_response(s,r,text(a.get('answer'),'Answer',12000),revision=a.get('revision'),submission_id=request_id,event_occurred=occurred)
            if verified:
                r['responses'][-1]['action_receipt_id']=verified['id']
                r['responses'][-1]['verified_action_receipt']=verified
            if occurred:routes.setdefault(route,[]).append(r['id'])
            if occurred and not preserve_control and any(n.get('request_id')==r['id'] and n['status']=='open' for n in s.get('communication_alerts',{}).values()):
                s.pop('communication_control',None)
                communications.adopt_open_failures(s)
            event(s,r['channel'],'Human response saved',a['answer'],'decision')
        ids=[]
        for route,requests in ([] if s.get('is_example') else routes.items()):
            d=outcomes.stage(s,'Assess the newly saved responses to these exact requests: '+', '.join(requests)+'. Continue only affected authorized work. Resolve what is settled; refresh the same request with only remaining useful instructions when needed. Reconcile interrupted local work and external receipts before deciding the next action; review restart-held tasks through review_framework.value.held_tasks rather than replaying them.',outcome_key=route,trigger='decision_batch')
            ids.append(d['id'])
            for identity in requests:
                row=next(r for r in s['decisions'] if r['id']==identity)
                row['response_delivery_id']=d['id']
                row['responses'][-1]['delivery_id']=d['id']
        from .requests import input_hold
        receipt={'id':request_id,'status':('held' if input_hold(s) else 'pending') if ids else 'recorded','delivery_ids':ids}
        s['answer_submissions'][request_id]={'signature':signature,'receipt':receipt}
        return receipt

    def apply_administrative_action(self,slug,identity,data):
        from . import administrative_actions as actions
        if set(data)-{'proposal_digest','adopt_prior_approval','respond'}:
            raise ValueError('Supply the exact reviewed action and response preference.')
        if type(data.get('respond',True)) is not bool:
            raise ValueError('The response preference must be boolean.')
        with self.lock:
            def apply(s):
                from .effort import account_maximum
                receipt=actions.apply(s,identity,data.get('proposal_digest'),self.workspace.location(slug),
                    maximum=account_maximum(self.provider),adopt_prior_approval=data.get('adopt_prior_approval',False))
                reply=None
                if data.get('respond',True):
                    reply=self._save_answers(s,[{'id':receipt['request_id'],'revision':receipt['request_revision'],
                        'answer':'Applied and verified through supported action '+identity+'. '+
                            ('Funded cumulative total '+str(receipt['authorized_total_seconds'])+' seconds; account revision '+str(receipt['account_revision'])+
                             '. Consumed effort retained: '+str(receipt['consumed_seconds'])+' seconds; remaining: '+str(receipt['effective_remaining_seconds'])+
                             ' seconds. Each model turn retains its separate runtime limit; owner continuation requires orchestrator assessment.'
                             if receipt['kind']=='effort_grant' else 'Current evidence assessment saved; original owner report and execution state preserved.'),
                        'action_receipt_id':identity}], 'administrative-action-'+identity)
                return {'receipt':receipt,'reply':reply}
            result=self.workspace.mutate(slug,apply)
            try:actions.export_receipt(self.workspace,slug,identity)
            except (ValueError,OSError) as exc:result['receipt_export_error']=str(exc)
            if data.get('respond',True):self._deliver_outcome_followups(slug)
            return result

    def reassess_checkpoint(self,slug,job_id,*,resumes_job_id=None):
        """Explicit fresh assessment after scope changes; never replay stale conclusions."""
        with self.lock:
            def stage(s):
                original=completion.source(s,job_id)
                if not original or not original.get('completion_handoff'):
                    raise ValueError('Choose a completed task with a recorded checkpoint.')
                if original['completion_handoff']['status'] in {'reviewed','cancelled'}:
                    raise ValueError('This checkpoint is already closed.')
                row=outcomes.get(s,original['outcome_key'])
                binding={'outcome_scope_revision':row['scope_revision'],'framework_revision':s['framework']['revision'],
                    'assessment_job_id':row['assessments'][-1]['job_id'] if row['assessments'] else original['id']}
                from .requirement_amendments import bindings
                binding['requirement_tokens']=bindings(s,row)
                identity='checkpoint-current-'+outcomes.issue_key(job_id,binding)
                old=next((d for d in s.get('outcome_outbox',[]) if d['id']==identity),None)
                if old:return old['id']
                prior=next(d for d in s['outcome_outbox'] if d['id']==original['completion_handoff']['delivery_id'])
                if prior['status']=='pending':prior.update(status='cancelled',error='Superseded by an explicit current-scope reassessment.')
                delivery=outcomes.stage(s,prior['prompt']+'\nThe human requests a fresh assessment against the current context: '
                    +json.dumps(binding)+'. Read the latest owner result and current framework. Do not replay earlier conclusions or repeat completed owner work.',
                    parent=job_id,trigger='checkpoint_reassessment',identity=identity)
                delivery.update(review_for=job_id,review_context=binding)
                if resumes_job_id or prior.get('job_id'):delivery['resumes_job_id']=resumes_job_id or prior['job_id']
                original['completion_handoff']={'delivery_id':identity,'status':'pending','at':now()}
                row['status']='review'
                event(s,'orchestrator','Current-scope checkpoint assessment requested',row['title'])
                return identity
            identity=self.workspace.mutate(slug,stage)
            self._deliver_outcome_followups(slug)
            return next(d for d in self.workspace.state_snapshot(slug)['outcome_outbox'] if d['id']==identity)

    def continue_task(self,slug,job_id):
        s=self.workspace.state_snapshot(slug);j=next((j for j in s['jobs'] if j['id']==job_id),None)
        if j and j['status']=='queued' and j.get('runtime_wait',{}).get('state')=='attention':
            with self.lock:
                def retry(state):
                    record=next(j for j in state['jobs'] if j['id']==job_id)
                    if record['status']!='queued' or record.get('runtime_wait',{}).get('state')!='attention':
                        raise ValueError('This session access request has already changed.')
                    if (state.get('project_control',{}).get('last_action') in {'pause','stop'}
                            or state.get('communication_control',{}).get('resume_required')):
                        raise ValueError('Resume project coordination before retrying session access.')
                    record['runtime_wait'].update(state='backoff',attempts=0,retry_at=now(),retry_requested_at=now())
                    event(state,record['channel'],'Session access retry requested','The same assignment, session and effort account will be checked again.')
                    return dict(record)
                record=self.workspace.mutate(slug,retry)
                self._dispatch(slug,record)
                return record
        if not j or (j['status'] not in {'failed','interrupted'} and not (j['status']=='cancelled' and j.get('review_for')) and not j.get('outcome_delivery_error') and not j.get('checkpoint_review_error')):raise ValueError('This task is not awaiting continuation.')
        old=next((j for j in s['jobs'] if j.get('resumes_job_id')==job_id),None)
        if old:return old
        if j.get('review_for'):
            try:completion.check_review_context(s,j)
            except ValueError:
                delivery=self.reassess_checkpoint(slug,j['review_for'],resumes_job_id=job_id)
                if not delivery.get('job_id'):raise ValueError(delivery.get('error') or 'The current-scope assessment awaits delivery.')
                return next(j for j in self.workspace.state_snapshot(slug)['jobs'] if j['id']==delivery['job_id'])
        extra={k:j[k] for k in ('on_completion','review_for','checkpoint_repair','reconcile_outcome_keys','review_context',
                               'owner_milestone','completion_scope') if k in j}
        report=None
        from .requirement_amendments import changed_since
        unchanged_requirements=not changed_since(s,j)
        if unchanged_requirements and j['status']=='failed' and not j.get('result_status') and not j.get('hard_limit_reached'):
            try:report=safe_file(self.workspace.location(slug),'artifacts/webui/reports/'+j['id']+'.json')
            except (ValueError,OSError):pass
        if report:
            data=report.read_bytes();result=json.loads(data)
            from .reviews import normalize_web_references
            from .project_wait_review import requires_review
            normalize_web_references(result);self._validate(result,j)
            if not (j.get('v3') and requires_review(result.get('coordination_disposition'))):
                return self.submit(slug,j['channel'],'Reapply the saved report through current validation and stale-scope checks; no model turn or repeated investigation.',
                    outcome_key=j.get('outcome_key'),model=j.get('model',''),model_reason='Saved report recovery; no model turn.',
                    trigger='report_retry',resumes_job_id=job_id,saved_report_job_id=job_id,
                    saved_report_sha256=hashlib.sha256(data).hexdigest(),**extra)
        return self.submit(slug,j['channel'],'Review saved outputs and the previous report first; finish only remaining authorized work.\n'+j['prompt'],
            outcome_key=j.get('outcome_key'),model=j.get('model',''),model_reason=j.get('model_reason',''),
            trigger='task_continue',resumes_job_id=job_id,budget_from_task_id=job_id if j.get('effort_limit_seconds') and j.get('outcome_key') else None,**extra)

    def start_project(self,slug):
        if self.workspace.state_snapshot(slug).get('communication_control',{}).get('resume_required'):
            return self.submit(slug,'orchestrator','Resume coordination after interruption. Inspect preserved outputs and exact external-owner receipts. '
                'Review restart-held queued tasks through review_framework.value.held_tasks; release only still-useful, authorized work. '
                'Do not replay interrupted or completed operations. Choose and record the next project action.',trigger='project_start')
        return super().start_project(slug)

    def stop_project(self,slug):
        with self.lock:
            ids=super().stop_project(slug)
            def cancel(s):
                for d in s.get('outcome_outbox',[]):
                    if d['status']=='pending':d.update(status='cancelled',error='Cancelled by the human project stop.',cancelled_at=now())
                for j in s['jobs']:
                    handoff=j.get('completion_handoff')
                    if handoff and handoff['status'] not in {'reviewed','cancelled'}:
                        handoff.update(status='cancelled',cancelled_at=now())
                        row=outcomes.get(s,j['outcome_key'])
                        if row['status']=='review':row['status']='ready'
            self.workspace.mutate(slug,cancel)
            return ids

    def resume_project(self,slug):
        with self.lock:
            s=self.workspace.state_snapshot(slug)
            if status_fields(s)['project_status']['state']!='paused':raise ValueError('Wait until current tasks finish before resuming.')
            def release(state):
                state.pop('communication_control',None)
                state['project_control']={'last_action':'resume','at':now()}
                if state['framework'].get('needs_coordination_review'):return None
                jobs=[]
                for j in state['jobs']:
                    if j['status']!='held' or j.get('framework_deferred'):continue
                    if j.get('outcome_key'):
                        try:outcomes.can_run(state,outcomes.get(state,j['outcome_key']))
                        except ValueError as exc:j.update(framework_deferred=True,framework_review=str(exc));continue
                    j.update(status='queued',resumed_at=now());jobs.append(dict(j))
                self._reconcile_owner_inputs(state)
                event(state,'orchestrator','Project resumed',str(len(jobs))+' saved tasks can continue.');return jobs
            jobs=self.workspace.mutate(slug,release)
            if jobs is None:
                jobs=[self.submit(slug,'orchestrator','Review the agreed working framework, any pending draft, held tasks and their actual affected scope. Continue or explicitly defer/cancel held tasks through review_framework.value.held_tasks. Unaffected accepted scope and bounded exploration may proceed. Never replay completed work.',trigger='framework_alignment')]
            else:
                for j in jobs:self._dispatch(slug,j)
                self._deliver_outcome_followups(slug)
            return jobs

    def _validate(self,result,job):
        super()._validate(result,job)
        if (job.get('owner_milestone') and job.get('outcome_key') and not job.get('restricted_stage')
                and result.get('outcome_update') is None):
            raise ValueError('Report progress, achievement, or infeasibility for the assigned result.')
        if result.get('effort_request') is not None and not job.get('outcome_key'):
            raise ValueError('Only the assigned owner requests effort against its unchanged goal.')
        if job.get('outcome_key') and (result.get('coordination_disposition') is not None or result.get('external_owner_assignments')):
            raise ValueError('The orchestrator owns project dispositions and external-owner assignments.')
        if result.get('workflow_update') is not None and not job.get('outcome_key'):
            raise ValueError('Only the assigned owner maintains its workflow.')
        if result.get('outcome_amendment_reviews') and (job.get('outcome_key') or job['channel']!='orchestrator'):
            raise ValueError('An owner cannot accept or dismiss its own goal-amendment proposal.')
        if result.get('outcome_amendments') and not job.get('outcome_key'):
            raise ValueError('Goal-amendment proposals must come from the assigned owner.')
        for field in ('outcome_amendments','outcome_amendment_reviews'):
            if not isinstance(result.get(field,[]),list) or len(result.get(field,[]))>8:
                raise ValueError('Return at most eight goal-amendment entries.')
        amendments=result.get('requirement_amendments',[])
        if not isinstance(amendments,list) or len(amendments)>16 or any(not isinstance(a,dict) for a in amendments):
            raise ValueError('Return at most 16 exact requirement amendments.')
        for assignment in result['assignments']:
            policy=completion.policy(assignment.get('on_completion'))
            scope = assignment.get('completion_scope', 'outcome')
            if scope not in ('outcome', 'bounded_contribution'):
                raise ValueError('Choose outcome or bounded_contribution for the assignment completion scope.')
            if scope == 'bounded_contribution' and policy['action'] != 'record_only':
                raise ValueError('Record the bounded contribution locally and report only a specific escalation when needed.')
            limit=assignment.get('turn_limit_seconds')
            if limit is not None and (type(limit) is not int or not 1<=limit<=getattr(self.provider,'timeout',10800)):
                raise ValueError('Declare a positive turn limit within the configured model-turn limit.')
            limit=assignment.get('effort_limit_seconds')
            from .effort import account_maximum
            if limit is not None and (type(limit) is not int or not 1<=limit<=account_maximum(self.provider)):
                raise ValueError('Declare a positive cumulative effort limit within the configured account limit.')
            if 'effort_plan' in assignment and not assignment.get('continues_task_id'):
                from .effort import policy,account_maximum
                policy(assignment.get('effort_plan'),assignment.get('effort_limit_seconds'),account_maximum(self.provider))
        for d in result['decisions']:
            if d.get('action_type','input') not in {'judgment','decision','preference','approval','input'}:raise ValueError('Invalid human action type.')
        info=result.get('information_reviews',[])
        if not isinstance(info,list) or len(info)>8:raise ValueError('Use at most eight meaningful information updates.')
        from .reviews import validate_references
        for row in info:
            for k in ('headline','summary','detail'):
                if not isinstance(row.get(k),str):raise ValueError('Information updates need readable explanation.')
            validate_references(row.get('references',[]))
