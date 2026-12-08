"""Behavioral checks for coherent delegation, precise inputs and exact returns."""
from copy import deepcopy
import threading

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web import delegation, ownership, outcomes, communications, completion
from fab_sync.capability_mcp import assignment_status_tool


class DelegationContractTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',baseline)
        for key in ('lighting','mechanics','delivery'):
            self.workspace.action('lamp','outcome.create',{'key':key,'title':'Useful '+key,
                'purpose':'Deliver a coherent capability.','success_criteria':'Evidence against the agreed result.',
                'owner':key+' owner','goal_ids':['g1'],
                'requirement_ids':[self.workspace.snapshot('lamp')['requirements'][0]['id']]})
        (self.project/'evidence.txt').write_text('Saved interface and acceptance evidence.')
        self.refs=[{'kind':'artifact','target':'evidence.txt','label':'Exact evidence'}]

    def review(self,**changes):
        body={'expected_revision':0,'rationale':'Lighting and mechanics can proceed independently.',
              'quality':'One owner integrates each accepted capability.', 'cost':'Avoid repeated central source-layer handoffs.',
              'elapsed_time':'Prepare both while purchased parts are in transit.', 'capabilities':[], 'dependencies':[],
              'decisions':[{'outcome_key':k,'action':'defer','reason':'Lower current priority.',
                            'wake_on':'Reconsider at integrated acceptance.'} for k in ('lighting','mechanics','delivery')]}
        body.update(changes);return body

    def apply(self,body,**changes):
        packet=report(delegation_review=body,**changes)
        return self.workspace.mutate('lamp',lambda s:delegation.apply(s,packet,{'id':'coordinator','channel':'orchestrator'},self.project))

    def dependency(self,activity='integrate',**changes):
        body={'key':'light-interface','provider':'lighting','consumer':'mechanics','activity':activity,
              'stage':'interface','required_output':'Pinned lighting command interface.',
              'acceptance':'The consumer can implement commands against the declared v1 contract.', 'references':self.refs}
        body.update(changes);return body

    def accept(self,key='light-interface',**changes):
        return dict({'key':key,'expected_plan_revision':1,'reason':'Inspected the pinned interface; it meets the stated input condition.',
                     'references':self.refs},**changes)

    def test_native_assignment_requires_portfolio_judgment(self):
        with self.assertRaisesRegex(ValueError,'Review delegation scale'):
            self.workspace.mutate('lamp',lambda s:delegation.apply(s,report(delegation_review=None),
                {'id':'coordinator','channel':'orchestrator'},self.project))

    def test_ready_work_cannot_be_silently_omitted(self):
        before=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'ready independent'):
            self.apply(self.review(decisions=[]))
        self.assertNotIn('delegation_plan',self.workspace.snapshot('lamp'))
        self.assertEqual(before['outcomes'],self.workspace.snapshot('lamp')['outcomes'])

    def test_selected_work_must_be_dispatched_in_same_response(self):
        body=self.review();body['decisions'][0]['action']='assign'
        with self.assertRaisesRegex(ValueError,'same response'):self.apply(body)

    def test_priority_serialization_is_explicit_and_versioned(self):
        self.apply(self.review())
        s=self.workspace.snapshot('lamp');p=s['delegation_plan']
        self.assertEqual(p['revision'],1);self.assertEqual(p['decisions']['lighting']['wake_on'],'Reconsider at integrated acceptance.')
        with self.assertRaisesRegex(ValueError,'plan changed'):self.apply(self.review())

    def test_unchanged_deferrals_need_no_repeated_planning_form(self):
        self.apply(self.review())
        s=self.workspace.snapshot('lamp');self.assertEqual(delegation.unreviewed_ready(s),[])
        self.workspace.mutate('lamp',lambda s:delegation.apply(s,report(delegation_review=None),
            {'id':'update','channel':'orchestrator'},self.project))
        self.assertEqual(self.workspace.snapshot('lamp')['delegation_plan']['revision'],1)
        self.assertEqual(len(s['delivery_metrics']['observed_ready_waits']),3)

    def test_two_selected_owners_start_together_in_one_discipline(self):
        entered=set();lock=threading.Lock();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):
                with lock:entered.add(j['outcome_key'])
                release.wait(5);return report()
            if j['trigger']!='chat':return report()
            body=self.review()
            for choice in body['decisions'][:2]:choice['action']='assign'
            assignments=[{'task':'Own the complete '+k+' result; organize your workflow.',
                'model':'fixture','model_reason':'Appropriate capability.','workstream_keys':[k],'expected_scope_revision':1,
                'on_completion':{'action':'record_only','reason':'','boundary':'local_result'},'effort_limit_seconds':60}
                for k in ('lighting','mechanics')]
            return report(delegation_review=body,assignments=assignments)
        runtime=OutcomeRuntime(self.workspace,provider,max_sessions=3,max_project_sessions=3);self.addCleanup(runtime.close)
        runtime.submit('lamp','orchestrator','Choose and dispatch the useful independent portfolio.')
        s=self.wait_for(lambda s:len(entered)==2 and sum(j['status']=='running' and bool(j.get('outcome_key')) for j in s['jobs'])==2)
        self.assertEqual(entered,{'lighting','mechanics'})
        self.assertEqual(s['delegation_plan']['revision'],1)
        release.set();self.wait_for(lambda s:all(j['status'] not in {'running','queued'} for j in s['jobs']))

    def test_activity_input_does_not_block_independent_preparation(self):
        self.apply(self.review(dependencies=[self.dependency()]))
        s=self.workspace.snapshot('lamp');row=s['outcomes']['mechanics'];outcomes.can_run(s,row)
        row['workflow']={'activities':[{'key':k,'status':'ready','waiting_for':'','depends_on':[]} for k in ('prepare','integrate')]}
        self.assertEqual([a['key'] for a in ownership.runnable(row,s)],['prepare'])

    def test_whole_outcome_input_blocks_only_consumer(self):
        self.apply(self.review(dependencies=[self.dependency(activity='')]))
        s=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'agreed input'):outcomes.can_run(s,s['outcomes']['mechanics'])
        outcomes.can_run(s,s['outcomes']['lighting']);outcomes.can_run(s,s['outcomes']['delivery'])

    def test_consumer_acceptance_unblocks_interface_without_provider_completion(self):
        self.apply(self.review(dependencies=[self.dependency()]))
        self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept()],
            {'id':'consumer','outcome_key':'mechanics'},self.project))
        s=self.workspace.snapshot('lamp');self.assertEqual(s['outcomes']['lighting']['status'],'ready')
        self.assertFalse(delegation.missing(s,'mechanics','integrate'))
        before=deepcopy(s['delegation_plan'])
        self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept()],
            {'id':'consumer','outcome_key':'mechanics'},self.project))
        self.assertEqual(before,self.workspace.snapshot('lamp')['delegation_plan'])

    def test_provider_cannot_accept_for_consumer(self):
        self.apply(self.review(dependencies=[self.dependency()]))
        with self.assertRaisesRegex(ValueError,'consuming owner'):
            self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept()],
                {'id':'provider','outcome_key':'lighting'},self.project))

    def test_new_scope_can_explicitly_replace_obsolete_dependency(self):
        self.apply(self.review(dependencies=[self.dependency()]))
        self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept()],
            {'id':'consumer','outcome_key':'mechanics'},self.project))
        self.workspace.action('lamp','outcome.edit',{'key':'lighting','expected_revision':1,'constraints':'Revised source target.'})
        self.apply(self.review(expected_revision=1,dependencies=[self.dependency(key='interface-v2',supersedes='light-interface')]))
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['delegation_plan']['dependencies']['light-interface']['status'],'superseded')
        self.assertEqual([d['key'] for d in delegation.missing(s,'mechanics','integrate')],['interface-v2'])
        self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept('interface-v2',expected_plan_revision=2)],
            {'id':'consumer','outcome_key':'mechanics'},self.project))
        self.assertFalse(delegation.missing(self.workspace.snapshot('lamp'),'mechanics','integrate'))

    def test_scope_gate_can_be_accepted_and_dispatched_in_one_review(self):
        self.apply(self.review(dependencies=[self.dependency(activity='')]))
        body=self.review(expected_revision=1);body['decisions'][1]['action']='assign'
        self.apply(body,dependency_acceptances=[self.accept()],assignments=[{'workstream_keys':['mechanics']}])
        s=self.workspace.snapshot('lamp');self.assertFalse(delegation.missing(s,'mechanics'))
        self.assertEqual(s['delegation_plan']['decisions']['mechanics']['action'],'assign')

    def test_owner_status_is_recorded_during_actual_runtime_start(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):
                emit('owner_status',{'task_id':j['id'],'scope_revision':j['outcome_scope_revision'],
                    'state':'accepted','summary':'I own the complete capability and will organize its workflow.','missing_inputs':[]})
                entered.set();release.wait(3)
            return report()
        runtime=OutcomeRuntime(self.workspace,provider);self.addCleanup(runtime.close)
        runtime.submit('lamp','owner','Own the capability.',outcome_key='lighting')
        self.assertTrue(entered.wait(3));s=self.workspace.snapshot('lamp')
        self.assertEqual(s['jobs'][0]['owner_acceptance']['state'],'accepted')
        self.assertEqual(s['jobs'][0]['communication_receipt']['state'],'context_checked')
        self.assertEqual(runtime.work_pool()['running'][0]['owner_acceptance']['state'],'accepted')
        release.set();self.wait_for(lambda s:all(j['status'] not in {'running','queued'} for j in s['jobs']))

    def test_acceptance_requires_evidence_and_current_scope(self):
        self.apply(self.review(dependencies=[self.dependency()]))
        with self.assertRaises(ValueError):
            self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept(references=[])],
                {'id':'consumer','outcome_key':'mechanics'},self.project))
        self.workspace.action('lamp','outcome.edit',{'key':'lighting','expected_revision':1,'constraints':'A changed boundary.'})
        with self.assertRaisesRegex(ValueError,'scope or requirements changed'):
            self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept()],
                {'id':'consumer','outcome_key':'mechanics'},self.project))

    def test_changed_accepted_bytes_reopen_only_the_exact_activity_input(self):
        self.apply(self.review(dependencies=[self.dependency()]))
        self.workspace.mutate('lamp',lambda s:delegation.accept_dependencies(s,[self.accept()],
            {'id':'consumer','outcome_key':'mechanics'},self.project))
        (self.project/'evidence.txt').write_text('Changed evidence bytes.')
        self.workspace.mutate('lamp',lambda s:delegation.refresh_inputs(s,self.project))
        s=self.workspace.snapshot('lamp');dep=s['delegation_plan']['dependencies']['light-interface']
        self.assertEqual(dep['status'],'open');self.assertEqual(len(dep['acceptance_history']),1)
        self.assertTrue(delegation.missing(s,'mechanics','integrate'))
        self.assertFalse(delegation.missing(s,'mechanics'));outcomes.can_run(s,s['outcomes']['mechanics'])

    def test_cycles_are_rejected_atomically(self):
        deps=[self.dependency(activity=''),self.dependency(activity='',key='reverse',provider='mechanics',consumer='lighting')]
        with self.assertRaisesRegex(ValueError,'dependency cycle'):self.apply(self.review(dependencies=deps))
        self.assertNotIn('delegation_plan',self.workspace.snapshot('lamp'))

    def test_shared_provider_stays_accountable(self):
        cap={'key':'capture','provider':'lighting','consumers':['mechanics','delivery'],'contract':'Versioned finalized-file contract.','references':self.refs}
        self.apply(self.review(capabilities=[cap]))
        with self.assertRaisesRegex(ValueError,'ownership is stable'):
            self.apply(self.review(expected_revision=1,capabilities=[{**cap,'provider':'delivery','consumers':['mechanics']}]))

    def test_local_result_cannot_be_an_approval_gate(self):
        with self.assertRaisesRegex(ValueError,'Routine local'):
            completion.policy({'action':'orchestrator_review','reason':'Inspect another source layer.','boundary':'local_result'})

    def test_owner_acceptance_is_distinct_bound_and_idempotent(self):
        s=self.workspace.snapshot('lamp');job={'id':'owner','outcome_key':'lighting','outcome_scope_revision':1}
        event={'task_id':'owner','scope_revision':1,'state':'accepted','summary':'Own the complete lighting result within the recorded boundary.','missing_inputs':[]}
        result=assignment_status_tool().handler(event)['owner_status']
        communications.owner_status(s,job,result);communications.owner_status(s,job,result)
        self.assertEqual(len(job['owner_status_events']),1);self.assertNotIn('communication_receipt',job)
        with self.assertRaisesRegex(ValueError,'own exact'):
            communications.owner_status(s,job,{**event,'task_id':'another'})

    def test_failed_review_can_be_closed_by_later_exact_disposition_once(self):
        s=self.workspace.snapshot('lamp');s['outcomes']['lighting']['status']='complete'
        original={'id':'owner','outcome_key':'lighting','status':'complete','framework_revision':1,
                  'outcome_scope_revision':1,'completion_handoff':{'status':'pending','delivery_id':'old-review'}}
        s['jobs']=[original,{'id':'failed-review','review_for':'owner','status':'failed'}]
        s['owner_returns']={'return:owner':{'status':'pending'}}
        update={'task_id':'owner','expected_framework_revision':1,'expected_scope_revision':1,
                'reason':'The exact saved result is accepted; the next source work is separately owned.','references':self.refs}
        completion.disposition_returns(s,[update],{'id':'later','channel':'orchestrator'},self.project)
        completion.disposition_returns(s,[update],{'id':'later','channel':'orchestrator'},self.project)
        self.assertEqual(original['completion_handoff']['status'],'reviewed')
        self.assertEqual(s['owner_returns']['return:owner']['status'],'assessed');self.assertEqual(len(s['jobs']),2)
        s['jobs'][1]['status']='running'
        with self.assertRaisesRegex(ValueError,'active reviewer'):
            completion.disposition_returns(s,[update],{'id':'another','channel':'orchestrator'},self.project)

    def reassessed_handoff(self):
        from fab_sync.web.requirement_amendments import bindings
        s=self.workspace.snapshot('lamp');row=s['outcomes']['lighting']
        original={'id':'owner','channel':'owner','outcome_key':'lighting','status':'complete','framework_revision':1,
                  'outcome_scope_revision':1,'requirement_tokens':bindings(s,row),
                  'on_completion':{'action':'orchestrator_review','reason':'Assess the saved source result.'},
                  'completion_handoff':{'status':'pending','delivery_id':'current-review'}}
        row.update(scope_revision=2,status='complete',assessments=[{'job_id':'owner'}])
        s['requirements'][0]['text']='Newly agreed requirement wording.'
        binding={'outcome_scope_revision':2,'framework_revision':1,'assessment_job_id':'owner',
                 'requirement_tokens':bindings(s,row)}
        reviewer={'id':'blocked-review','channel':'orchestrator','review_for':'owner',
                  'review_context':deepcopy(binding),'status':'complete',
                  'framework_review_delivery':{'status':'blocked','error':'The human reply changed.'}}
        s['jobs']=[original,reviewer]
        s['outcome_outbox']=[{'id':'current-review','status':'delivered','review_for':'owner',
                              'review_context':binding,'job_id':'blocked-review'}]
        s['owner_returns']={'return:owner':{'status':'pending'}}
        update={'task_id':'owner','expected_framework_revision':1,'expected_scope_revision':2,
                'reason':'Current-context evidence supersedes the old source checkpoint; retain the bounded result.',
                'references':self.refs}
        return s,update

    def test_current_reassessment_allows_later_evidenced_disposition_without_owner_replay(self):
        s,update=self.reassessed_handoff()
        self.workspace.mutate('lamp',lambda state:state.update(s))
        before=self.workspace.snapshot('lamp')
        self.workspace.mutate('lamp',lambda state:completion.disposition_returns(
            state,[update],{'id':'fresh-assigner','channel':'orchestrator'},self.project))
        after=self.workspace.snapshot('lamp');h=after['jobs'][0]['completion_handoff']
        self.assertEqual(h['status'],'reviewed');self.assertEqual(h['review_job_id'],'fresh-assigner')
        self.assertEqual(h['disposition_reassessment_id'],'current-review')
        self.assertEqual(h['disposition_context'],s['outcome_outbox'][0]['review_context'])
        self.assertEqual(len(after['jobs']),2);self.assertEqual(after['owner_returns']['return:owner']['status'],'assessed')
        for key in ('outcomes','requirements','outcome_outbox','effort_accounts'):
            self.assertEqual(after.get(key),before.get(key),key)
        self.workspace.mutate('lamp',lambda state:completion.disposition_returns(
            state,[update],{'id':'fresh-assigner','channel':'orchestrator'},self.project))
        self.assertEqual(after['jobs'],self.workspace.snapshot('lamp')['jobs'])

    def test_current_reassessment_rejects_drift_and_incomplete_binding_without_mutation(self):
        changes=[lambda s:s['outcomes']['lighting'].update(scope_revision=3),
                 lambda s:s['framework'].update(revision=2),
                 lambda s:s['requirements'][0].update(text='Changed again.'),
                 lambda s:s['outcomes']['lighting'].update(assessments=[{'job_id':'new-owner-result'}]),
                 lambda s:s['outcome_outbox'][0].update(review_context={}),
                 lambda s:s['outcome_outbox'][0]['review_context'].update(requirement_tokens={}),
                 lambda s:s['outcome_outbox'][0].update(job_id='missing'),
                 lambda s:s['outcome_outbox'][0].update(review_for='another-owner'),
                 lambda s:s['jobs'][1].update(review_context={})]
        for change in changes:
            s,update=self.reassessed_handoff();change(s);before=deepcopy(s)
            with self.subTest(change=change),self.assertRaises(ValueError):
                completion.disposition_returns(s,[update],{'id':'fresh','channel':'orchestrator'},self.project)
            self.assertEqual(s,before)

    def test_current_reassessment_preserves_active_review_owner_and_evidence_guards(self):
        for scenario in ('active','owner','evidence'):
            s,update=self.reassessed_handoff();job={'id':'fresh','channel':'orchestrator'}
            if scenario=='active':s['jobs'][1]['status']='running'
            elif scenario=='owner':job.update(outcome_key='lighting',channel='designing')
            else:update['references']=[]
            before=deepcopy(s)
            with self.subTest(scenario=scenario),self.assertRaises(ValueError):
                completion.disposition_returns(s,[update],job,self.project)
            self.assertEqual(s,before)

    def test_current_reassessment_can_close_superseded_handoff_only_for_bound_latest_result(self):
        s,update=self.reassessed_handoff();s['outcomes']['lighting']['assessments']=[{'job_id':'later-owner'}]
        s['jobs'].append({'id':'later-owner','status':'complete','outcome_key':'lighting','outcome_scope_revision':2})
        for binding in (s['outcome_outbox'][0]['review_context'],s['jobs'][1]['review_context']):
            binding['assessment_job_id']='later-owner'
        completion.disposition_returns(s,[update],{'id':'fresh','channel':'orchestrator'},self.project)
        self.assertEqual(s['jobs'][0]['completion_handoff']['status'],'reviewed')
        self.assertEqual(s['jobs'][-1]['id'],'later-owner');self.assertEqual(len(s['jobs']),3)

    def test_metrics_do_not_invent_cost_or_quality(self):
        data=self.workspace.snapshot('lamp')['delivery_metrics']
        self.assertEqual(set(data['ready_unassigned']),{'lighting','mechanics','delivery'})
        self.assertNotIn('dollar_cost',data);self.assertNotIn('quality_score',data)
        self.assertIn('unknown',data['measurement_limits'])
