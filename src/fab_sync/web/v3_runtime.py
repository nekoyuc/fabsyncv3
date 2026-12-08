"""Stage 1 execution on the retained, durable outcome scheduler."""
from copy import deepcopy
import os
import sqlite3
import re
import time

from . import coordination_batch
from .outcome_runtime import OutcomeRuntime
from .v3_policy import admit_job, available_effort, elapsed, initialize, now


class ResultContextChanged(ValueError):
    """New scope needs reassessment, not another report against the old scope."""


class V3Runtime(OutcomeRuntime):
    def recover(self):
        super().recover()
        for p in self.workspace.projects():
            if p.get('available'):
                slug = p['slug']
                with self.lock:
                    view = self.workspace.read_pass(slug).view('project_control', job_fields=('status','trigger'))
                    if view.get('project_control', {}).get('last_action') == 'pause' and sum(
                            j['status'] == 'held' and j.get('trigger') in coordination_batch.TRIGGERS for j in view['jobs']) > 1:
                        self.workspace.mutate(slug, coordination_batch.compact_held)
                self.workspace.deliver_knowledge(slug)
                self._recover_local(slug)

    def check_communications(self, slug):
        reads=self.workspace.read_pass(slug)
        self._recover_local(slug,reads=reads)
        self.workspace.deliver_knowledge(slug,reads=reads)
        return super().check_communications(slug,reads=reads)

    def _recover_local(self, slug, *, reads=None):
        """Reconcile confirmed local exits autonomously; never replay uncertain work."""
        with self.lock:
            reads=reads or self.workspace.read_pass(slug)
            state=reads.view('v3_recovery','project_control')
            recovery=state.get('v3_recovery')
            if not recovery or recovery['status']=='dispatched' or state.get('project_control',{}).get('last_action') in {'pause','stop'}:
                return
            def reconcile(s):
                record=s.get('v3_recovery')
                if not record or record['status']=='dispatched' or s.get('project_control',{}).get('last_action') in {'pause','stop'}:
                    return False
                uncertain=[]
                for j in s['jobs']:
                    if j['status']!='interrupted' or j.get('runtime_release',{}).get('process_exit_confirmed'):continue
                    instance=j.get('runtime_instance',{});pid=instance.get('pid')
                    if not instance and not j.get('turn_started_at'):continue
                    if type(pid) is int and pid>0:
                        try:os.kill(pid,0)
                        except ProcessLookupError:continue
                        except PermissionError:pass
                    uncertain.append(j['id'])
                record.update(status='custody_unknown' if uncertain else 'quiescent',uncertain_task_ids=uncertain,checked_at=now())
                if uncertain:return False
                s.pop('communication_control',None)
                from .outcomes import stage
                delivery=stage(s,'The app restarted. Prior local model processes are confirmed exited or never reached model start. '
                    'Inspect preserved outputs and interrupted reports, keep consumed effort, and reconcile current accepted scope. '
                    'Choose useful next work autonomously. Review restart-held instructions before release through review_framework. '
                    'Do not replay completed work or infer external commitments. No client execution-plan or internal funding approval is required.',
                    trigger='restart_reconciliation',identity='restart:'+record['id'])
                record.update(status='dispatched',delivery_id=delivery['id'])
                return True
            if self.workspace.mutate(slug,reconcile):self._deliver_outcome_followups(slug)

    def _queue_manager_review(self, state):
        super()._queue_manager_review(state)
        from .outcomes import stage
        for notice in list(state.get('communication_alerts', {}).values()):
            if notice['status']!='open' or notice.get('recovery_delivery_id'):
                continue
            source=next((j for j in state['jobs'] if notice['id'].endswith(j['id'])),None)
            if not source or source.get('execution_unsettled'):
                continue
            if (source.get('trigger') in {'coordination_recovery','restart_reconciliation','action_reconciliation','bounded_round'}
                    or source.get('coordination_inputs') and notice['id'] == 'gap:'+source['id']):
                notice.update(recovery_state='blocked',owner='Application recovery')
                continue
            if source.get('error_kind')=='context_limit':
                from .v3_context import queue_recovery
                queue_recovery(state,source,notice)
                continue
            delivery=stage(state,'Recover internal coordination for task '+source['id']+'. '+notice['reason']+
                '\nInspect saved reports and files. Correct the internal report or coordinate still-useful authorized work. '
                'Do not replay completed operations. Record a concrete disposition if the technical blocker persists. '
                'This is one bounded internal recovery, not a client execution-plan or funding question.',
                trigger='coordination_recovery',parent=source['id'],identity='recovery:'+source['id'])
            notice.update(recovery_delivery_id=delivery['id'],recovery_state='queued')
        pending=[c['id'] for c in state.get('action_conflicts',{}).values() if c['status']=='open' and not c.get('delivery_id')]
        if pending:
            delivery=stage(state,'Reconcile these saved action conflicts: '+', '.join(pending)+'. Inspect exact payloads and current bindings. Correct only affected actions and explicitly resolve, defer or discard each conflict. Do not redo saved work or request client approval for internal repair.',
                trigger='action_reconciliation',identity='actions:'+__import__('fab_sync.web.v3_policy',fromlist=['digest']).digest(pending))
            for identity in pending:state['action_conflicts'][identity]['delivery_id']=delivery['id']
        return None

    def _enqueue_job(self, state, job):
        initialize(state)
        if job.get('trigger')=='project_intake':
            from .v3_context import prepare
            from .context import DEFAULT_CONTEXT_MAX_CHARS
            from pathlib import Path
            prepare({**state,'path':str(self.workspace.location(state['slug']))},job,models=[],skills=[],
                knowledge_root=str(self.workspace.root/'knowledge'),
                path=lambda name:str(Path('artifacts/webui/.context')/(job['id']+'-000000000000')/(name+'.json')),
                max_chars=getattr(self.provider,'context_max_chars',DEFAULT_CONTEXT_MAX_CHARS))
        if job.get('outcome_key') and not job.get('effort_account_id'):
            accounts = [a for a in state.get('effort_accounts', {}).values()
                if a['outcome_key'] == job['outcome_key'] and a['scope_revision'] == job['outcome_scope_revision']]
            if accounts:
                job['v3_rebase_account'] = accounts[-1]['id']
            else:
                from .effort import initialize as account, account_maximum
                limit = job.setdefault('effort_limit_seconds', min(1800, int(getattr(self.provider, 'timeout', 10800))))
                plan = {'purpose': 'initial_allowance', 'reason': 'Internal working allocation; the orchestrator may revise it toward the unchanged goal.',
                    'estimate': {'remaining_min_seconds': 0, 'remaining_max_seconds': min(limit, 86400),
                        'confidence': 'low', 'basis': 'Initial allocation; replace with an evidence-based estimate as work develops.'},
                    'revision_ceiling_seconds': limit, 'review_after_seconds': 0}
                account(state, job, plan, account_maximum(self.provider))
        job = admit_job(state, job)
        if job.get('trigger') in coordination_batch.TRIGGERS:
            coordination_batch.compact(state, job['status'], exclude=self.running_jobs)
        return job

    def _remaining_allowance(self, job):
        remaining = super()._remaining_allowance(job)
        return min(remaining, job.get('v3_reserved_seconds', remaining))

    def _run(self, slug, job, stop):
        # Reserve at dispatch under the scheduler lock, including parallel owners.
        with self.lock:
            def reserve(s):
                j = next(j for j in s['jobs'] if j['id'] == job['id'])
                if j['status']!='queued':return deepcopy(j), []
                control=s.get('project_control',{}).get('last_action')
                if control in {'pause','stop'}:
                    j.update(status='held' if control=='pause' else 'cancelled')
                    j['held_at' if control=='pause' else 'finished_at']=now()
                    return deepcopy(j), []
                merged = coordination_batch.prepare(s, j) if j.get('trigger') in coordination_batch.TRIGGERS else []
                if j['status'] != 'queued':
                    return deepcopy(j), merged
                self._rebase(s, j)
                internal = super(V3Runtime, self)._remaining_allowance(j)
                client = available_effort(s, exclude_task_id=j['id'])
                amount = min(internal, client)
                if amount <= 0:
                    if client <= 0:
                        j.update(status='held', held_at=now(), client_bound_reached=True,
                            error='The explicit client effort bound or stop time has been reached. Saved work is held.')
                    else:
                        from .outcomes import stage
                        j.update(status='failed', finished_at=now(), error_kind='internal_allocation',
                            error='Internal working allocation exhausted; the orchestrator will assess remaining value and effort.')
                        delivery = stage(s, 'The internal working allocation for '+j['id']+
                            ' is exhausted. Inspect saved work, consumed effort and remaining value. Revise the internal allocation '
                            'and continue the same account if worthwhile, or record a concrete wait or deferral. '
                            'No client funding approval is needed unless a separate explicit client bound must change.',
                            trigger='effort_review', parent=j['id'], identity='allocation:'+j.get('effort_account_id',j['id'])+':'+str(j.get('effort_account_revision',1)))
                        j['effort_review_delivery_id'] = delivery['id']
                else:
                    j['v3_reserved_seconds'] = amount
                return deepcopy(j), merged
            try:
                reserved, merged = self.workspace.mutate(slug, reserve)
                job.update(reserved)
                for identity in merged:
                    self.stops.pop(identity, None)
                if merged:
                    self._pump()
            except (ValueError,KeyError) as exc:
                def reject(s):
                    j=next(j for j in s['jobs'] if j['id']==job['id'])
                    j.update(status='failed',finished_at=now(),error=str(exc),error_kind='context_changed')
                    self._queue_manager_review(s)
                    return deepcopy(j)
                job.update(self.workspace.mutate(slug,reject))
            if job['status']!='queued':
                self.stops.pop(job['id'], None)
                self.active_owners.discard(self._slot(slug, job))
                self.running_jobs.pop(job['id'], None)
                self._pump()
                self._deliver_outcome_followups(slug)
                return
        try:
            super()._run(slug, job, stop)
        finally:
            with self.lock:
                self.workspace.mutate(slug, lambda s: next(j for j in s['jobs'] if j['id'] == job['id']).pop('v3_reserved_seconds', None))
                self.workspace.deliver_knowledge(slug)

    def _rebase(self, state, job):
        if job.pop('v3_rebase_account', None):
            from .effort import carry
            prior = next((j for j in reversed(state['jobs']) if j['id'] != job['id']
                and j.get('outcome_key') == job['outcome_key'] and j.get('effort_account_id')), None)
            if prior:
                job['budget_used'] = prior.get('budget_used', 0) + elapsed(prior)
                carry(state, job, prior)

    def _prepare_outcome(self, state, job):
        initialize(state)
        from fab_sync.project_registry import read_json
        manifest=read_json(self.workspace.location(state['slug'])/'.fabsync-project.json',{})
        job.update(v3=True, slug=state['slug'],source_project_id=manifest.get('project_id'))
        self._rebase(state, job)
        super()._prepare_outcome(state, job)
        from .knowledge import selection
        from .physical_resources import selection as resource_selection
        job['physical_resource_context']=resource_selection(self.workspace.root,state,job)
        try:
            job['knowledge_context']=selection(self.workspace.root,state,job)
        except (ValueError,OSError,sqlite3.Error) as exc:
            job['knowledge_context']=[]
            job['knowledge_lookup_error']=str(exc)[:1000]

    def _produce_result(self, state, job, emit, stop):
        from .v3_protocol import normalize
        if job.get('saved_report_job_id'):
            return super()._produce_result(state, job, emit, stop)
        from fab_sync.project_registry import write_json
        from .v3_actions import partition
        from .project_wait_review import requires_review, snapshot as project_view, verified_review
        began=time.monotonic();original_limit=job['task_time_limit']
        for attempt in range(2):
            raw=None;received=False
            path=self.workspace.location(state['slug'])/'artifacts/webui/reports/raw'/(job['id']+'-'+str(attempt+1)+'.json')
            try:
                raw=self.provider(state,job,emit,stop);received=True
                write_json(path,{'job_id':job['id'],'attempt':attempt+1,'raw':raw})
                complete=normalize(raw,job)
                self._validate(complete,job)
                if complete.get('v3_knowledge_actions'):
                    from .knowledge_actions import stage
                    with self.lock:self.workspace.mutate(state['slug'],lambda s:stage(s,complete['v3_knowledge_actions'],job))
                if stop.is_set():raise InterruptedError('Report delivery stopped.')
                def partition_current(s):
                    disposition=complete.get('coordination_disposition')
                    if job.get('runtime_instance') and requires_review(disposition):
                        record=next(j for j in s['jobs'] if j['id']==job['id'])
                        reviewed=verified_review(record,disposition)
                        if project_view(s,job['id'])['fingerprint']!=reviewed['fingerprint']:
                            raise ValueError('Project work changed after the wait review. Read the current view and reconsider.')
                    return partition(s,raw,job,self.workspace.location(state['slug']))
                with self.lock:
                    central,conflicts=self.workspace.mutate(state['slug'],partition_current)
                    state=self.workspace.execution_snapshot(state['slug'])
                if conflicts and attempt==0:
                    raise ValueError('Correct the conflicting independent actions locally: '+'; '.join(conflicts)+
                        '. Re-emit the still-needed dependent actions. Already committed actions have receipts; preserve them.')
                result=normalize(central,job)
                write_json(self.workspace.location(state['slug'])/'artifacts/webui/reports'/(job['id']+'.json'),result)
                self._validate_semantics(state,result,job)
                # Independent conflicts do not discard the valid dependent delivery.
                return result
            except (ValueError,KeyError,TypeError) as exc:
                from json import JSONDecodeError
                if not received and not isinstance(exc,JSONDecodeError):raise
                write_json(path,{'job_id':job['id'],'attempt':attempt+1,'raw':raw,'error':str(exc)})
                if isinstance(exc,ResultContextChanged):raise
                remaining=original_limit-(time.monotonic()-began)
                if attempt or remaining<=1 or stop.is_set():raise
                emit('activity',{'title':'Owner correcting its report','detail':str(exc)[:2000]})
                state=self.workspace.execution_snapshot(state['slug'])
                job={**job,'prompt':job['prompt']+'\nYour action report was rejected: '+str(exc)[:2000]+
                    '\nCorrect only the report against saved evidence. Check action_receipts: only actions with saved receipts have committed. Re-emit omitted independent actions that have no receipt, and preserve committed actions, files, scope and consumed effort.',
                    'task_time_limit':remaining}
        raise AssertionError('unreachable')

    def _validate_semantics(self, state, result, job):
        """Run the actual dependent-delivery handlers on an isolated candidate.

        This includes assignment, workflow, checkpoint, effort and disposition
        semantics. A second, partial validator drifts from the commit path.
        """
        candidate=deepcopy(state)
        preview_job=deepcopy(job)
        try:self._check_result_context(candidate,preview_job)
        except (ValueError,KeyError) as exc:raise ResultContextChanged(str(exc)) from exc
        record=next(j for j in candidate['jobs'] if j['id']==job['id'])
        record.update(status='complete',finished_at=now(),assignments=deepcopy(result['assignments']),
                      headline=result['headline'],summary=result['summary'],result_status=result['status'])
        previous_scopes={k:r['scope_revision'] for k,r in candidate.get('outcomes',{}).items()}
        if result.get('coordination_plans') and result.get('coordination_patches'):
            raise ValueError('Use plan for an initial complete plan, or patch_plan for changed entries in an existing plan, never both.')
        project=self.workspace.location(state['slug'])
        # Install dependent records only on the candidate, so new owners exist
        # when checking delegation interfaces and activity dependencies.
        from .external import apply_record
        for update in result.get('external_updates',[]):
            apply_record(candidate,update,project,actor=job.get('owner_label','Orchestrator'),job_id=job['id'])
        from .framework import deliver_review,review
        deliver_review(candidate,deepcopy(result),preview_job,project,retry=True)
        for tracking in result.get('framework_reviews',[]):review(candidate,tracking,preview_job)
        self._after_outcome_result(candidate,deepcopy(result),preview_job,False,previous_scopes,preview=True)

    def _handoff_intents(self, state, result, project):
        from .ownership import evidence
        from .requirement_amendments import check_bindings
        for update in result.get('handoff_dispositions',[]):
            if update.get('disposition')!='accept_result':continue
            original=next((j for j in state['jobs'] if j['id']==update.get('task_id')),None)
            row=state.get('outcomes',{}).get((original or {}).get('outcome_key'))
            if (not original or original['status']!='complete' or not original.get('completion_handoff')
                    or not row or row.get('goal_attainment')!='achieved'
                    or row['scope_revision']!=update.get('expected_scope_revision')
                    or original.get('outcome_scope_revision')!=row['scope_revision']
                    or state['framework']['revision']!=update.get('expected_framework_revision')
                    or (row.get('assessments') and row['assessments'][-1]['job_id']!=original['id'])):
                raise ValueError('Accept only the exact current, achieved owner result and checkpoint scope.')
            from .scope import check
            check(state,original,row)
            check_bindings(state,original.get('requirement_tokens'))
            evidence(state,update.get('references',[]),project)
            row['status']='complete'

    def _validate(self, result, job):
        super()._validate(result, job)
        from .contracts import human_input
        for plan in result.get('coordination_plans',[])+result.get('coordination_patches',[]):
            for p in plan.get('prerequisites',[]):
                if p.get('owner_type')=='human':human_input(p)

    def _after_outcome_result(self, state, result, job, blocked=False, previous_scopes=None,*,preview=False):
        if not blocked:
            from .knowledge import KnowledgeLibrary
            def check_references(value):
                if isinstance(value,dict):
                    if value.get('kind')=='knowledge' and isinstance(value.get('target'),str) and value['target'].startswith('K-'):
                        match=re.fullmatch(r'(K-[a-f0-9]{16})@([1-9][0-9]*)',value['target'])
                        if not match:raise ValueError('A native Knowledge reference needs its exact ID@version.')
                        try:KnowledgeLibrary(self.workspace.root).get(match[1],int(match[2]))
                        except FileNotFoundError:raise ValueError('The cited native Knowledge version is unavailable: '+value['target']) from None
                    for key,item in value.items():
                        if key!='v3_knowledge_actions':check_references(item)
                elif isinstance(value,list):
                    for item in value:check_references(item)
            check_references(result)
            from .effort_scope import review as reconcile_effort_scope
            reconcile_effort_scope(state, result, job, self.workspace.location(state['slug']))
            self._handoff_intents(state,result,self.workspace.location(state['slug']))
            for item in result.get('v3_reopens', []):
                row=state.get('outcomes',{}).get(item.get('key'))
                feedback=state.get('result_feedback',{}).get(item.get('feedback_id'))
                package=state.get('result_packages',{}).get((feedback or {}).get('result_id'),{})
                affected=set(package.get('outcome_keys',[]))|{j.get('outcome_key') for j in state['jobs'] if j['id'] in package.get('independent_check_task_ids',[])}
                if (not row or item.get('expected_scope_revision')!=row['scope_revision'] or not feedback
                        or feedback['kind']!='request_changes' or row['key'] not in affected):
                    raise ValueError('Reopen only the exact outcome and scope affected by explicit change feedback.')
                from .workspace import text
                reason=text(item.get('reason'),'Reopening reason',4000)
                row.setdefault('attainment_history',[]).append({'at':now(),'prior':row.get('goal_attainment'),
                    'feedback_id':feedback['id'],'reason':reason,'by':job['id']})
                row.update(goal_attainment='progress',status='ready',client_feedback_pending=feedback['id'])
        super()._after_outcome_result(state, result, job, blocked, previous_scopes)
        if not blocked:
            if job.get('outcome_key'):
                record=next(j for j in state['jobs'] if j['id']==job['id'])
                if record.get('completion_result'):
                    from .communications import reference_versions
                    record['v3_evidence_versions']=reference_versions(state,record['completion_result'].get('references',[]),self.workspace.location(state['slug']))
            from .v3_results import publish
            for data in result.get('v3_results', []):
                publish(state, data, job, self.workspace.location(state['slug']),archive=not preview)

    def evaluate_result(self, slug, data):
        from .v3_results import feedback
        with self.lock:
            receipt = self.workspace.mutate(slug, lambda s: feedback(s, data, self.workspace.location(slug)))
            self._deliver_outcome_followups(slug)
            return receipt

    def set_authority(self, slug, data):
        from .v3_policy import save_authority
        with self.lock:
            result = self.workspace.mutate(slug, lambda s: save_authority(s, data))
            # Tightening a client bound takes effect immediately, including live turns.
            state = self.workspace.state_snapshot(slug)
            a=state['authority']
            reserved=sum(max(elapsed(j),j.get('v3_reserved_seconds',0)) for j in state['jobs'])
            over_budget=a.get('hard_effort_seconds') is not None and reserved>a['hard_effort_seconds']
            from datetime import datetime,timezone,timedelta
            earlier_stop=bool(a.get('stop_at') and any(j['status']=='running' and
                datetime.fromisoformat(j.get('started_at') or now())+timedelta(seconds=j.get('v3_reserved_seconds',0))>datetime.fromisoformat(a['stop_at']) for j in state['jobs']))
            if over_budget or earlier_stop:
                for identity, running in list(self.running_jobs.items()):
                    if running['slug'] == slug:
                        self.cancel(slug, identity)
            if available_effort(state)>0 and state.get('project_control',{}).get('last_action') not in {'pause','stop'}:
                def release(s):
                    ready=[]
                    for j in s['jobs']:
                        if j['status']=='held' and j.get('client_bound_reached'):
                            j.update(status='queued');j.pop('client_bound_reached',None);j.pop('error',None)
                            ready.append(deepcopy(j))
                    return ready
                for j in self.workspace.mutate(slug,release):self._dispatch(slug,j)
            return result
