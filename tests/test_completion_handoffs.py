"""Completion obligations survive model omissions, delivery failures and restarts."""
from copy import deepcopy
import json
import threading
from urllib.request import Request, urlopen

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web import completion
from fab_sync.web.framework import save as save_framework
from fab_sync.web.outcomes import create, stage
from fab_sync.web.outcome_contract import schema
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import WebServer
from fab_sync.web.workspace import Workspace


CHECKPOINT={'action':'orchestrator_review','reason':'Assess the saved candidate before choosing its next engineering stage.'}


class CompletionHandoffTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            create(s,{'key':'candidate','title':'Useful candidate','purpose':'Explore a candidate within the agreed envelope.',
                'success_criteria':'A saved candidate with explicit limitations.','owner':'Candidate owner',
                'tags':[],'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']]})
        self.workspace.mutate('lamp',baseline)

    def runtime(self,provider):
        runtime=OutcomeRuntime(self.workspace,provider);self.addCleanup(runtime.close);return runtime

    def assign(self,r,**extra):
        return r.submit('lamp','owner','Prepare the bounded candidate.',outcome_key='candidate',on_completion=CHECKPOINT,**extra)

    def done(self,s):return bool(s['jobs']) and all(j['status'] not in {'queued','running','stopping'} for j in s['jobs'])

    def review_plan(self,state,status='complete',**extra):
        o=state['outcomes']['candidate']
        return {'expected_revision':state.get('coordination_plan',{}).get('revision',0),
            'summary':'The candidate has an explicit next disposition.','prerequisites':[],
            'workstreams':[{'key':o['key'],'title':o['title'],'reason':'The saved candidate has been assessed.',
                'next_step':'Review when the human chooses to authorize another stage.' if status=='deferred' else 'The defined scope is complete.',
                'status':status,'prerequisite_keys':[],
                **{k:deepcopy(o[k]) for k in ('owner','success_criteria','goal_ids','requirement_ids','tags','work_kind')},
                'expected_scope_revision':o['scope_revision'],**extra}]}

    def reviewed(self,state):return any(j.get('completion_handoff',{}).get('status')=='reviewed' for j in state['jobs']) and self.done(state)

    def test_superseded_failed_checkpoint_does_not_replace_current_outcome_status(self):
        row = {'key': 'candidate', 'title': 'Useful candidate', 'status': 'deferred',
               'assessments': [{'job_id': 'old-result'}, {'job_id': 'current-result'}]}
        original = {'id': 'old-result', 'outcome_key': row['key'], 'status': 'complete',
                    'completion_handoff': {'status': 'pending', 'delivery_id': 'checkpoint'}}
        reviewer = {'id': 'review', 'channel': 'orchestrator', 'status': 'failed',
                    'error': 'The historical review did not save a disposition.'}
        delivery = {'id': 'checkpoint', 'job_id': reviewer['id'], 'status': 'delivered'}
        state = {'jobs': [original, reviewer], 'outcomes': {row['key']: row}, 'outcome_outbox': [delivery]}
        before = deepcopy(state)

        self.assertIsNone(completion.view(state, row))
        self.assertIsNone(completion.summary(state))
        self.assertEqual(state, before)

        delivery['review_context'] = {'assessment_job_id': 'current-result'}
        self.assertEqual(completion.view(state, row)['error'], reviewer['error'])
        self.assertEqual(completion.summary(state)['state'], 'coordination_needed')

        delivery.pop('review_context')
        reviewer['status'] = 'running'
        self.assertEqual(completion.view(state, row)['status'], 'running')

    def test_omitted_model_handoff_is_delivered_once_and_review_owns_disposition(self):
        calls=[];requirements=deepcopy(self.workspace.snapshot('lamp')['requirements'])
        def provider(s,j,*args):
            calls.append(j['channel'])
            return report() if j.get('outcome_key') else report(coordination_plans=[self.review_plan(s)])
        r=self.runtime(provider);self.assign(r);s=self.wait_for(self.reviewed)
        for _ in range(2):
            self.workspace.mutate('lamp',completion.reconcile);r._deliver_outcome_followups('lamp')
        s=self.workspace.snapshot('lamp')
        self.assertEqual(calls,['owner','orchestrator'])
        self.assertEqual(len(s['outcome_outbox']),1)
        self.assertEqual(s['jobs'][0]['status'],'complete')
        self.assertEqual(s['jobs'][1]['review_for'],s['jobs'][0]['id'])
        self.assertEqual(s['outcomes']['candidate']['status'],'complete')
        self.assertEqual(s['requirements'],requirements)
        self.assertIn('Completed task report',s['jobs'][1]['prompt'])

    def test_result_ready_is_distinct_from_outcome_complete_and_names_next_owner(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if not j.get('outcome_key'):
                entered.set();release.wait(3);return report(coordination_plans=[self.review_plan(s)])
            return report()
        r=self.runtime(provider);self.assign(r);self.assertTrue(entered.wait(2))
        s=self.workspace.snapshot('lamp');row=s['outcome_views'][0]
        self.assertEqual(s['jobs'][0]['status'],'complete')
        self.assertEqual(row['status'],'review')
        self.assertEqual(row['completion_review']['owner'],'Orchestrator')
        self.assertEqual(row['completion_review']['status'],'running')
        release.set();self.wait_for(self.reviewed)

    def test_routine_progress_does_not_wake_coordinator(self):
        calls=[]
        def provider(s,j,*args):calls.append(j['id']);return report()
        r=self.runtime(provider);r.submit('lamp','owner','Prepare a routine result.',outcome_key='candidate')
        s=self.wait_for(lambda s:len(s['jobs'])==1 and self.done(s))
        self.workspace.mutate('lamp',completion.reconcile);r._deliver_outcome_followups('lamp')
        self.assertEqual(len(calls),1)
        self.assertEqual(s['jobs'][0]['outcome_key'],'candidate')
        self.assertEqual(len(s['owner_returns']),1)
        self.assertEqual(next(iter(s['owner_returns'].values()))['status'],'recorded')


    def test_explicit_issue_and_assigned_checkpoint_share_one_review(self):
        def provider(s,j,*args):
            return (report(coordination_issue={'kind':'scope_change','summary':'The candidate needs a changed operating envelope.','references':[]})
                if j.get('outcome_key') else report(coordination_plans=[self.review_plan(s,'deferred')]))
        r=self.runtime(provider);self.assign(r);s=self.wait_for(self.reviewed)
        self.assertEqual(len(s['jobs']),2);self.assertEqual(len(s['outcome_outbox']),1)
        self.assertIn('changed operating envelope',s['jobs'][1]['prompt'])
        self.assertEqual(s['outcomes']['candidate']['status'],'deferred')

    def test_authorized_local_continuation_carries_checkpoint_and_time_budget(self):
        def provider(s,j,*args):
            if not j.get('outcome_key'):return report(coordination_plans=[self.review_plan(s)])
            if not j.get('continuation_of'):return report(status='active',continue_work=True,continuation_prompt='Finish the same candidate check.')
            return report()
        r=self.runtime(provider);self.assign(r);s=self.wait_for(self.reviewed)
        self.assertEqual(len(s['jobs']),3)
        first,continuation,review=s['jobs']
        self.assertEqual(continuation['on_completion'],CHECKPOINT)
        self.assertEqual(continuation['continuation_of'],first['id'])
        self.assertIn('budget_used',continuation)
        self.assertNotIn('completion_handoff',first)
        self.assertEqual(review['review_for'],continuation['id'])

    def test_missing_checkpoint_disposition_gets_one_bounded_reconciliation(self):
        r=self.runtime(lambda *args:report());self.assign(r)
        s=self.wait_for(lambda s:len(s['jobs'])==3 and self.done(s))
        self.assertEqual([j['trigger'] for j in s['jobs'][1:]],['completion_checkpoint','checkpoint_reconciliation'])
        self.assertEqual(s['jobs'][0]['completion_handoff']['status'],'needs_attention')
        self.assertEqual(s['project_status']['label'],'Checkpoint review needs attention')
        for _ in range(2):
            self.workspace.mutate('lamp',completion.reconcile);r._deliver_outcome_followups('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),3)
        r.provider=lambda s,*args:report(coordination_plans=[self.review_plan(s,'deferred')])
        r.continue_task('lamp',s['jobs'][-1]['id']);s=self.wait_for(self.reviewed)
        self.assertEqual(len(s['jobs']),4)
        self.assertEqual(s['outcomes']['candidate']['status'],'deferred')

    def test_unassigned_ready_checkpoint_gets_only_one_reconciliation_path(self):
        def provider(s,j,*args):return report() if j.get('outcome_key') else report(coordination_plans=[self.review_plan(s,'ready')])
        r=self.runtime(provider);self.assign(r)
        s=self.wait_for(lambda s:len(s['jobs'])==3 and self.done(s))
        self.assertEqual([j['trigger'] for j in s['jobs'][1:]],['completion_checkpoint','checkpoint_reconciliation'])
        self.assertEqual(s['project_status']['label'],'Checkpoint review needs attention')

    def test_orchestrator_assignment_persists_policy_through_durable_delivery(self):
        def provider(s,j,*args):
            if j.get('outcome_key'):return report()
            if j.get('review_for'):return report(coordination_plans=[self.review_plan(s)])
            return report(coordination_plans=[self.review_plan(s,'ready')],assignments=[{
                'workstream_keys':['candidate'],'expected_scope_revision':1,
                'task':'Prepare the candidate within the current authorization.','model':'fixture-model',
                'model_reason':'A bounded candidate assessment.','on_completion':CHECKPOINT}])
        r=self.runtime(provider);r.submit('lamp','orchestrator','Assign the bounded candidate and review its result.')
        s=self.wait_for(self.reviewed)
        self.assertEqual(len(s['jobs']),3)
        self.assertEqual(s['outcome_outbox'][0]['on_completion'],CHECKPOINT)
        self.assertEqual(s['jobs'][1]['on_completion'],CHECKPOINT)

    def test_idle_unfinished_local_work_gets_one_reconciliation_without_replaying_owner(self):
        calls=[]
        def provider(s,j,*args):calls.append(j['channel']);return report(status='active')
        r=self.runtime(provider)
        r.submit('lamp','owner','Prepare the first useful result.',outcome_key='candidate')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(calls,['owner','orchestrator'])
        self.assertEqual(s['jobs'][1]['trigger'],'execution_reconciliation')
        self.assertEqual(s['project_status']['label'],'Next action needs coordination')
        self.workspace.mutate('lamp',completion.reconcile);r._deliver_outcome_followups('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),2)

    def test_explicit_local_human_wait_is_already_owned(self):
        r=self.runtime(lambda *args:report(status='needs_input',decisions=[{'authority_area':'personal_preference','headline':'Which candidate?',
            'summary':'Choose the candidate to assess.','detail':'','options':['A','B'],'action_type':'preference'}]))
        r.submit('lamp','owner','Compare the options.',outcome_key='candidate');s=self.wait_for(self.done)
        self.assertEqual(len(s['jobs']),1);self.assertEqual(s['outcomes']['candidate']['status'],'waiting')

    def test_named_issue_already_has_a_coordination_handoff(self):
        def provider(s,j,*args):
            if j.get('outcome_key'):return report(status='blocked',coordination_issue={
                'kind':'shared_resource','summary':'A shared fixture needs a priority decision.','references':[]})
            return report(status='needs_input',decisions=[{'authority_area':'personal_preference','headline':'Which outcome goes first?',
                'summary':'Choose the shared fixture priority.','detail':'','options':['Candidate','Other']}])
        r=self.runtime(provider);r.submit('lamp','owner','Assess the shared fixture.',outcome_key='candidate')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(len(s['outcome_outbox']),1)
        self.assertEqual(s['jobs'][1]['trigger'],'outcome_issue')

    def test_pause_holds_checkpoint_and_resume_delivers_it(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if j.get('outcome_key'):entered.set();release.wait(3);return report()
            return report(coordination_plans=[self.review_plan(s)])
        r=self.runtime(provider);self.assign(r);self.assertTrue(entered.wait(2));r.pause_project('lamp');release.set()
        s=self.wait_for(lambda s:len(s['jobs'])==2 and s['project_status']['state']=='paused')
        self.assertEqual(s['jobs'][1]['status'],'held')
        self.assertEqual(s['outcome_views'][0]['completion_review']['status'],'held')
        r.resume_project('lamp');self.wait_for(self.reviewed)

    def test_stop_cancels_checkpoint_and_reconciliation_cannot_resurrect_it(self):
        r=self.runtime(lambda *args:report());r.pause_project('lamp');self.assign(r)
        # Simulate a valid result committed just before its handoff is delivered.
        def committed(s):
            j=s['jobs'][0];j.update(status='complete',result_status='complete',completion_result=report()['outcome_update'])
            completion.reconcile(s)
        self.workspace.mutate('lamp',committed);r.stop_project('lamp');r.recover()
        s=self.workspace.snapshot('lamp')
        self.assertEqual(len(s['jobs']),1);self.assertEqual(s['outcome_outbox'][0]['status'],'cancelled')
        self.assertEqual(s['project_status']['state'],'stopped')
        self.assertIsNone(s['outcome_views'][0]['completion_review'])

    def test_stopped_review_requires_explicit_continuation(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):return report()
            entered.set();stop.wait(3);release.wait(3);return report(coordination_plans=[self.review_plan(s)])
        r=self.runtime(provider);self.assign(r);self.assertTrue(entered.wait(2))
        s=self.workspace.snapshot('lamp');review=s['jobs'][1]
        r.cancel('lamp',review['id']);release.set();self.wait_for(self.done)
        self.workspace.mutate('lamp',completion.reconcile);r._deliver_outcome_followups('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),2)
        r.provider=lambda s,*args:report(coordination_plans=[self.review_plan(s)])
        r.continue_task('lamp',review['id']);s=self.wait_for(self.reviewed)
        self.assertEqual(len(s['jobs']),3)

    def test_restart_repairs_missing_durable_handoff_without_rerunning_owner(self):
        def committed(s):
            j={'id':'saved-owner','channel':'owner','outcome_key':'candidate','owner_label':'Candidate owner',
                'role':'manager','prompt':'Prepare the candidate.','status':'complete','parent':None,
                'created_at':'2026-01-01T00:00:00+00:00','finished_at':'2026-01-01T00:01:00+00:00',
                'framework_revision':s['framework']['revision'],'outcome_scope_revision':1,'v3':True,
                'on_completion':CHECKPOINT,'completion_result':report()['outcome_update']}
            s['jobs'].append(j)
            s['outcomes']['candidate'].update(status='complete',assessments=[{'job_id':j['id']}])
        self.workspace.mutate('lamp',committed)
        path=self.project/'artifacts/webui/reports/saved-owner.json';path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(report()))
        calls=[]
        def provider(s,j,*args):calls.append(j['channel']);return report(coordination_plans=[self.review_plan(s)])
        r=self.runtime(provider);r.recover();s=self.wait_for(self.reviewed)
        r.recover();r._deliver_outcome_followups('lamp')
        self.assertEqual(calls,['orchestrator']);self.assertEqual(len(s['outcome_outbox']),1)
        self.assertEqual(json.loads(path.read_text()),report())

    def test_scope_change_blocks_checkpoint_before_model_and_keeps_saved_result(self):
        def provider(s,j,*args):return report()
        r=self.runtime(provider);r.pause_project('lamp');self.assign(r)
        def committed(s):
            j=s['jobs'][0];j.update(status='complete',completion_result=report()['outcome_update'])
            completion.reconcile(s)
        self.workspace.mutate('lamp',committed)
        self.workspace.action('lamp','outcome.edit',{'key':'candidate','expected_revision':1,'success_criteria':'A different intended result.'})
        r._deliver_outcome_followups('lamp');s=self.workspace.snapshot('lamp')
        self.assertEqual(len(s['jobs']),1)
        self.assertIn('scope changed',s['outcome_outbox'][0]['error'])

    def test_unrelated_resource_draft_preserves_checkpoint_delivery(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if j.get('outcome_key'):return report()
            entered.set();release.wait(3);return report(coordination_plans=[self.review_plan(s)])
        r=self.runtime(provider);self.assign(r);self.assertTrue(entered.wait(2))
        def change(s):
            content=deepcopy(s['framework']['content']);content['resources']='A newer resource envelope.'
            save_framework(s,{'expected_revision':s['framework']['revision'],'content':content},self.project)
        self.workspace.mutate('lamp',change);release.set()
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(s['jobs'][1]['status'],'complete')
        self.assertIsNotNone(s.get('coordination_plan'))
        self.assertEqual(s['jobs'][0]['completion_handoff']['status'],'reviewed')

    def test_stale_pending_checkpoint_has_idempotent_fresh_assessment_path(self):
        r=self.runtime(lambda s,*args:report(coordination_plans=[self.review_plan(s)]))
        r.pause_project('lamp');self.assign(r)
        def committed(s):
            j=s['jobs'][0];j.update(status='complete',completion_result=report()['outcome_update'])
            completion.reconcile(s)
        self.workspace.mutate('lamp',committed)
        self.workspace.action('lamp','outcome.edit',{'key':'candidate','expected_revision':1,'success_criteria':'A newly scoped result.'})
        r._deliver_outcome_followups('lamp');source=self.workspace.snapshot('lamp')['jobs'][0]
        first=r.reassess_checkpoint('lamp',source['id']);second=r.reassess_checkpoint('lamp',source['id'])
        self.assertEqual(first['id'],second['id'])
        s=self.workspace.snapshot('lamp');self.assertEqual(len(s['jobs']),2)
        self.assertEqual(s['jobs'][1]['review_context']['outcome_scope_revision'],2)
        self.assertEqual(s['outcome_outbox'][0]['status'],'cancelled')
        r.resume_project('lamp');s=self.wait_for(self.reviewed)
        self.assertEqual(s['outcomes']['candidate']['scope_revision'],2)
        self.assertEqual(s['outcomes']['candidate']['status'],'complete')

    def test_explicit_stale_review_continuation_uses_fresh_model_context(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set);calls=[]
        def provider(s,j,*args):
            calls.append(j['id'])
            if j.get('outcome_key'):return report()
            entered.set();release.wait(3);return report(coordination_plans=[self.review_plan(s)])
        r=self.runtime(provider);self.assign(r);self.assertTrue(entered.wait(2))
        def change(s):
            content=deepcopy(s['framework']['content']);content['scope']='A materially different accepted outcome scope.'
            save_framework(s,{'expected_revision':1,'content':content},self.project)
            s['framework']['aligned_revision']=s['framework']['revision']  # Explicit client acceptance in this fixture.
        self.workspace.mutate('lamp',change);release.set()
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s));failed=s['jobs'][1]
        recovery=r.continue_task('lamp',failed['id']);s=self.wait_for(self.reviewed)
        self.assertEqual(len(calls),3)
        self.assertEqual(recovery['review_context']['framework_revision'],2)
        self.assertNotIn('saved_report_job_id',recovery)
        self.assertEqual(s['jobs'][1]['recovery_job_id'],recovery['id'])

    def test_failed_review_waits_for_explicit_recovery_and_preserves_checkpoint(self):
        calls=[]
        def provider(s,j,*args):
            calls.append(j['channel'])
            if not j.get('outcome_key'):raise ValueError('Selected model is at capacity.')
            return report()
        r=self.runtime(provider);self.assign(r)
        s=self.wait_for(lambda s:len(s['jobs'])==2 and self.done(s))
        self.assertEqual(s['project_status']['label'],'Checkpoint review needs attention')
        r._deliver_outcome_followups('lamp');self.assertEqual(calls,['owner','orchestrator'])
        r.provider=lambda s,*args:report(coordination_plans=[self.review_plan(s)])
        recovery=r.continue_task('lamp',s['jobs'][1]['id']);s=self.wait_for(self.reviewed)
        self.assertEqual(recovery['review_for'],s['jobs'][0]['id'])
        self.assertEqual(len(s['jobs']),3)

    def test_assignment_schema_and_validation_require_specific_checkpoint_purpose(self):
        assignment=schema('orchestrator')['properties']['assignments']['items']
        self.assertIn('on_completion',assignment['required'])
        r=self.runtime(lambda *args:report())
        for value in ({'action':'orchestrator_review','reason':''},{'action':'anything','reason':'Review.'}):
            with self.assertRaises(ValueError):r.submit('lamp','owner','Prepare a candidate.',outcome_key='candidate',on_completion=value)
        self.assertEqual(self.workspace.snapshot('lamp')['jobs'],[])

    def test_client_preference_does_not_require_or_accept_a_framework_proposal(self):
        before=self.workspace.snapshot('lamp')['framework']
        def provider(s,j,*args):
            if j.get('outcome_key'):return report()
            return report(status='needs_input',coordination_plans=[self.review_plan(s,'deferred')],decisions=[{'authority_area':'personal_preference',
                'headline':'Which visual direction do you prefer?', 'summary':'Choose a warmer or a cooler finish for the proposed result.',
                'detail':'Purchases and physical work remain stopped.','options':['Warmer','Cooler'],
                'action_type':'preference','review_target':None}])
        r=self.runtime(provider);self.assign(r);s=self.wait_for(self.reviewed)
        self.assertEqual(s['framework'],before)
        self.assertEqual(s['decisions'][0]['action_type'],'preference')
        self.assertEqual(s['project_status']['label'],'Waiting for your decision')

    def test_conditional_request_is_not_counted_as_immediate_input_while_running(self):
        from fab_sync.web.requests import create as request
        from fab_sync.web.workspace import project_status
        s=self.workspace.snapshot('lamp')
        request(s,{'authority_area':'personal_preference','headline':'Network testing is deferred','summary':'No action until revisiting tests.',
            'detail':'','options':[],'timing':'event','when':'Only if testing is revisited.'},'orchestrator')
        s['jobs'].append({'id':'running','channel':'orchestrator','status':'running'})
        status=project_status(s)
        self.assertEqual(status['state'],'running');self.assertEqual(status['pending_decisions'],1)
        self.assertNotIn('awaiting your input',status['detail'])

    def test_assignment_scope_is_checked_again_at_outbox_delivery(self):
        r=self.runtime(lambda *args:report())
        self.workspace.mutate('lamp',lambda s:stage(s,'Work against scope revision 1.',outcome_key='candidate',expected_scope_revision=1))
        self.workspace.action('lamp','outcome.edit',{'key':'candidate','expected_revision':1,'success_criteria':'An updated scope.'})
        r._deliver_outcome_followups('lamp');s=self.workspace.snapshot('lamp')
        self.assertEqual(s['jobs'],[]);self.assertIn('scope changed',s['outcome_outbox'][0]['error'])

    def test_event_dependency_of_deferred_work_does_not_claim_global_human_wait(self):
        def plan(s):
            p=self.review_plan(s,'deferred');p['prerequisites']=[{'authority_area':'external_commitment','key':'network','title':'Network test deferred',
                'owner':'Project lead','owner_type':'human','status':'open','timing':'event',
                'action':'No action now. Decide only when revisiting tests.','completion':'An explicit test scope.',
                'when':'Only if testing is revisited.','references':[]}]
            p['workstreams'][0]['prerequisite_keys']=['network'];return p
        def provider(s,j,*args):return report() if j.get('outcome_key') else report(coordination_plans=[plan(s)])
        r=self.runtime(provider);self.assign(r);s=self.wait_for(self.reviewed)
        self.assertEqual(s['project_status']['state'],'deferred')
        self.assertEqual(len(s['decisions']),1)

    def test_http_assignment_preserves_completion_contract(self):
        r=self.runtime(lambda s,j,*args:report() if j.get('outcome_key') else report(coordination_plans=[self.review_plan(s)]))
        server=WebServer(('127.0.0.1',0),self.workspace,r)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        data=json.dumps({'outcome_key':'candidate','message':'Prepare the candidate.', 'on_completion':CHECKPOINT}).encode()
        req=Request('http://127.0.0.1:'+str(server.server_address[1])+'/api/projects/lamp/chat',data=data,
            headers={'Content-Type':'application/json','X-FabSync-Token':server.token})
        with urlopen(req,timeout=3) as response:self.assertEqual(json.load(response)['job']['on_completion'],CHECKPOINT)
        self.wait_for(self.reviewed)
