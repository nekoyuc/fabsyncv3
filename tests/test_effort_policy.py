"""Funding decisions retain the assigned boundary, spent effort and hard ceilings."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import threading

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web import effort,ownership,outcomes,communications


ESTIMATE={'remaining_min_seconds':20,'remaining_max_seconds':90,'confidence':'low','basis':'Two checks remain; the interface is uncertain.'}
PLAN={'purpose':'initial_allowance','reason':'Fund independent preparation before judging further work.',
      'estimate':ESTIMATE,'revision_ceiling_seconds':120,'review_after_seconds':20}


class EffortPolicyTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def seed(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            outcomes.create(s,{'key':'a','title':'Useful result','purpose':'Deliver useful work.',
                'success_criteria':'A saved and checked result.','owner':'Owner A',
                'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']]},actor='Orchestrator')
        self.workspace.mutate('lamp',seed)
        (self.project/'proof.txt').write_text('Saved partial result and checks.')
        self.refs=[{'kind':'artifact','target':'proof.txt','label':'Saved evidence'}]

    def seed_account(self):
        def seed(s):
            from fab_sync.web.requirement_amendments import bindings
            moment=datetime.now(timezone.utc)
            j={'id':'owner','channel':'owner','outcome_key':'a','status':'complete',
               'outcome_scope_revision':1,'framework_revision':s['framework']['revision'],
               'assigned_boundary':ownership.boundary(s['outcomes']['a']),
               'requirement_tokens':bindings(s,s['outcomes']['a']),'effort_limit_seconds':60,
               'budget_used':10,'started_at':(moment-timedelta(seconds=30)).isoformat(),'finished_at':moment.isoformat()}
            effort.initialize(s,j,PLAN,10800);s['jobs'].append(j)
        self.workspace.mutate('lamp',seed)

    def revise(self,**changes):
        revision={'task_id':'owner','expected_revision':1,'authorized_total_seconds':100,
            'reason':'Saved checks justify a final integration attempt.','remaining_work':'Complete the two remaining checks.',
            'references':self.refs,**changes}
        return self.workspace.mutate('lamp',lambda s:effort.review(s,{'effort_revisions':[revision]},
            {'id':'assigner','channel':'orchestrator'},self.project))

    def request(self):
        return {'additional_seconds':40,'estimate':ESTIMATE,'remaining_work':'Two independent checks remain.',
                'expected_value':'Close the documented integration gap.','missing_inputs':['Exact purchased-part interface.'],
                'references':self.refs}

    def test_initial_allowance_is_distinct_from_estimate_and_ceiling(self):
        self.seed_account();s=self.workspace.snapshot('lamp');a=s['effort_accounts']['owner']
        self.assertEqual(a['authorized_total_seconds'],60);self.assertEqual(a['policy']['estimate']['remaining_max_seconds'],90)
        self.assertEqual(a['policy']['revision_ceiling_seconds'],120)
        for changes in ({'revision_ceiling_seconds':59},{'revision_ceiling_seconds':10801},{'review_after_seconds':60},{'purpose':'promise'}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):effort.policy({**PLAN,**changes},60,10800)

    def test_revision_preserves_scope_consumption_and_original_job(self):
        self.seed_account();before=self.workspace.snapshot('lamp');self.revise();after=self.workspace.snapshot('lamp')
        self.assertEqual(before['jobs'],after['jobs']);self.assertEqual(before['outcomes'],after['outcomes'])
        account=after['effort_accounts']['owner'];self.assertEqual(account['revision'],2)
        self.assertEqual(account['consumed_at_decision'],40);self.assertEqual(len(account['history']),1)
        carried={};self.assertTrue(effort.carry(after,carried,after['jobs'][0]));self.assertEqual(carried['effort_limit_seconds'],100)
        self.assertNotIn('history',effort.context(after,carried)['account'])

    def test_revision_requires_original_ceiling_and_current_revision(self):
        self.seed_account()
        for changes in ({'authorized_total_seconds':60},{'expected_revision':0}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.revise(**changes)
        self.assertEqual(self.workspace.snapshot('lamp')['effort_accounts']['owner']['revision'],1)
        self.revise(authorized_total_seconds=121)
        self.assertEqual(self.workspace.snapshot('lamp')['effort_accounts']['owner']['revision'],2)

    def test_running_or_unsettled_account_cannot_be_revised(self):
        self.seed_account()
        for changes in ({'status':'running'},{'status':'complete','execution_unsettled':True}):
            self.workspace.mutate('lamp',lambda s:s['jobs'][0].update(changes))
            with self.assertRaisesRegex(ValueError,'settled'):self.revise()

    def test_changed_scope_requirements_or_framework_invalidates_funding(self):
        self.seed_account();original=self.workspace.snapshot('lamp')
        for mutate in (lambda s:s['outcomes']['a'].update(constraints='Changed authority'),
                       lambda s:s['framework']['content'].update(scope='A materially different project scope'),
                       lambda s:s['requirements'][0].update(text='Changed scope')):
            s=deepcopy(original);mutate(s)
            with self.assertRaises(ValueError):effort.carry(s,{},s['jobs'][0])

    def test_old_branch_and_new_plan_cannot_reset_allowance(self):
        self.seed_account();s=self.workspace.snapshot('lamp');old=s['jobs'][0]
        newer={**deepcopy(old),'id':'newer'};s['jobs'].append(newer)
        with self.assertRaisesRegex(ValueError,'latest'):effort.carry(s,{},old)
        with self.assertRaisesRegex(ValueError,'reset'):effort.initialize(s,{**old,'id':'reset'},PLAN,10800)

    def test_legacy_grants_are_not_silently_converted(self):
        self.seed_account()
        self.workspace.mutate('lamp',lambda s:(s['effort_accounts'].clear(),s['jobs'][0].pop('effort_account_id')))
        with self.assertRaisesRegex(ValueError,'legacy'):self.revise()
        s=self.workspace.snapshot('lamp');self.assertFalse(effort.carry(s,{},s['jobs'][0]))

    def test_owner_cannot_fund_itself_or_fund_achieved_goal(self):
        self.seed_account();s=self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'assigner'):effort.review(s,{'effort_revisions':[{}]},s['jobs'][0],self.project)
        self.workspace.mutate('lamp',lambda s:s['outcomes']['a'].update(goal_attainment='achieved'))
        with self.assertRaisesRegex(ValueError,'achieved'):self.revise()

    def test_request_is_once_and_deferral_does_not_grant_or_run_work(self):
        self.seed_account()
        def change(s):
            for _ in range(2):effort.request(s,self.request(),s['jobs'][0],self.project)
            effort.review(s,{'effort_decisions':[{'task_id':'owner','action':'wait_for_input','reason':'The interface is necessary.',
                'wake_on':'The vendor supplies the exact interface.'}]},{'id':'assigner','channel':'orchestrator'},self.project)
        self.workspace.mutate('lamp',change);s=self.workspace.snapshot('lamp')
        self.assertEqual(len(s['outcome_outbox']),1);self.assertEqual(len(s['jobs']),1)
        self.assertEqual(s['effort_accounts']['owner']['authorized_total_seconds'],60)
        self.assertEqual(s['effort_requests']['owner']['status'],'wait_for_input')

    def test_owner_estimate_uses_existing_acceptance_and_progress(self):
        self.seed_account();s=self.workspace.snapshot('lamp');j=s['jobs'][0];j['status']='running'
        data={'state':'accepted','summary':'Understand the unchanged goal.','scope_revision':1,'task_id':'owner','missing_inputs':[],
              'effort_estimate':ESTIMATE}
        communications.owner_status(s,j,data)
        communications.owner_status(s,j,{**data,'state':'progress','summary':'One check is complete.'})
        self.assertEqual(j['effort_estimate'],ESTIMATE);self.assertEqual(len(j['owner_status_events']),2)

    def test_explicit_continuation_carries_revised_total_and_spent_time(self):
        self.seed_account();self.revise()
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        runtime=OutcomeRuntime(self.workspace,lambda *a:self.fail('Held work must not execute.'));self.addCleanup(runtime.close)
        j=runtime.submit('lamp','owner','Complete the remaining checks.',outcome_key='a',budget_from_task_id='owner',effort_limit_seconds=60)
        self.assertEqual(j['status'],'held');self.assertEqual(j['effort_account_revision'],2)
        self.assertEqual(j['budget_used'],40);self.assertEqual(j['effort_limit_seconds'],100)
        self.assertEqual(runtime._remaining_allowance(j),60)

    def test_cumulative_balance_is_not_subtracted_from_the_model_turn_maximum(self):
        def provider(*args):self.fail('No model turn is needed.')
        provider.timeout=10800
        runtime=OutcomeRuntime(self.workspace,provider);self.addCleanup(runtime.close)
        j={'effort_limit_seconds':17878,'budget_used':6961.748743}
        self.assertEqual(runtime._remaining_allowance(j),10800)
        self.assertEqual(runtime._remaining_allowance({**j,'budget_used':12000}),5878)
        self.assertEqual(runtime._remaining_allowance({**j,'budget_used':17879}),-1)
        self.assertEqual(runtime._remaining_allowance({**j,'turn_limit_seconds':300,'turn_used_seconds':20}),280)
        self.assertAlmostEqual(runtime._remaining_allowance({**j,'restricted_cumulative_limit_seconds':7078}),116.251257)

    def test_same_account_continuation_does_not_inherit_old_total_as_turn_limit(self):
        self.seed_account()
        def fund(s):
            a=s['effort_accounts']['owner'];a.update(authorized_total_seconds=17878,revision=2)
            a['policy']['revision_ceiling_seconds']=17878
            s['jobs'][0].update(effort_limit_seconds=7078,budget_used=6931.748743)
            s.update(project_control={'last_action':'pause'})
        self.workspace.mutate('lamp',fund)
        def provider(*args):self.fail('Maintenance fixture must remain held.')
        provider.timeout=10800
        runtime=OutcomeRuntime(self.workspace,provider);self.addCleanup(runtime.close)
        j=runtime.submit('lamp','owner','Continue the same unchanged work.',outcome_key='a',budget_from_task_id='owner',effort_limit_seconds=7078)
        self.assertEqual(j['status'],'held');self.assertEqual(j['effort_account_id'],'owner')
        self.assertAlmostEqual(j['budget_used'],6961.748743)
        self.assertEqual(j['effort_limit_seconds'],17878)
        self.assertNotIn('turn_limit_seconds',j)
        self.assertEqual(runtime._remaining_allowance(j),10800)

    def test_explicit_narrower_assignment_cap_survives_local_continuation(self):
        self.seed_account();self.revise()
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        runtime=OutcomeRuntime(self.workspace,lambda *a:self.fail('Held fixture.'));self.addCleanup(runtime.close)
        j=runtime.submit('lamp','owner','Complete two checks.',outcome_key='a',budget_from_task_id='owner',turn_limit_seconds=25)
        self.assertEqual(runtime._remaining_allowance(j),25)
        def settle(s):
            row=next(r for r in s['jobs'] if r['id']==j['id']);moment=datetime.now(timezone.utc)
            row.update(status='complete',started_at=(moment-timedelta(seconds=10)).isoformat(),finished_at=moment.isoformat())
        self.workspace.mutate('lamp',settle)
        next_job=runtime.submit('lamp','owner','Complete the remaining check.',outcome_key='a',continuation_of=j['id'])
        self.assertEqual(next_job['turn_limit_seconds'],25);self.assertEqual(next_job['turn_used_seconds'],10)
        self.assertEqual(runtime._remaining_allowance(next_job),15)

    def test_initial_policy_uses_separate_configured_cumulative_limit(self):
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause'}))
        def provider(*args):self.fail('Held fixture.')
        provider.timeout=60;provider.max_account_effort_seconds=20000
        runtime=OutcomeRuntime(self.workspace,provider);self.addCleanup(runtime.close)
        j=runtime.submit('lamp','owner','Work within the agreed goal.',outcome_key='a',effort_limit_seconds=15000,
            effort_plan={**PLAN,'revision_ceiling_seconds':18000})
        self.assertEqual(j['effort_limit_seconds'],15000);self.assertEqual(runtime._remaining_allowance(j),60)
        with self.assertRaisesRegex(ValueError,'model-turn limit'):
            runtime.submit('lamp','owner','Invalid cap.',outcome_key='a',turn_limit_seconds=61)

    def test_provider_never_exceeds_model_turn_limit_for_large_account(self):
        from unittest.mock import patch
        from test_web import AgentAccessTests
        from fab_sync.app_server import AppServerError
        from fab_sync.web.agents import CodexProvider,AgentTimeout
        client=AgentAccessTests.fake_client(self);clock=[0.0]
        def receive(deadline):
            clock[0]=deadline
            raise AppServerError('Timed out waiting for Codex App Server')
        client._receive=receive
        with patch('fab_sync.web.agents.time.monotonic',side_effect=lambda:clock[0]):
            with self.assertRaises(AgentTimeout):
                CodexProvider(self.repo,timeout=60,max_account_effort_seconds=86400)._turn(client,
                    self.workspace.snapshot('lamp'),{'channel':'owner','role':'manager','prompt':'Bounded work.',
                        'task_time_limit':17878},lambda *a:None,threading.Event())
        self.assertEqual(clock[0],60)

    def test_orderly_partial_return_has_one_effort_review_and_no_owner_loop(self):
        calls=[]
        def provider(s,j,*args):
            calls.append(j['trigger'])
            if j.get('outcome_key'):
                return report(outcome_update={'exists':'Saved partial output.','changed':'Completed one check.',
                    'uncertainties':['Exact interface missing.'],'next_step':'Assess useful remaining work.',
                    'references':self.refs,'goal_attainment':'progress'},effort_request=self.request(),continue_work=True)
            return report(effort_decisions=[{'task_id':s['jobs'][0]['id'],'action':'defer',
                'reason':'Preserve the result until the interface is available.','wake_on':'The interface is supplied.'}],
                coordination_disposition={'state':'deferred','reason':'Wait for the interface.','wake_on':'The interface is supplied.',
                    'wait_for':[],'references':self.refs,'goal_ids':['g1'],'economic_stop':{
                        'independent_work_considered':'Partial work is saved; the remaining digital check needs the interface.',
                        'why_not_worthwhile':'Another unchanged attempt cannot improve the result without that input.'}})
        runtime=OutcomeRuntime(self.workspace,provider);self.addCleanup(runtime.close)
        runtime.submit('lamp','owner','Work on the unchanged goal.',outcome_key='a',effort_limit_seconds=60,effort_plan=PLAN)
        s=self.wait_for(lambda s:len(s['jobs'])>=2 and all(j['status'] not in {'running','queued','stopping'} for j in s['jobs']))
        self.assertEqual(len(s['jobs']),2);self.assertEqual(s['jobs'][0]['status'],'complete')
        self.assertEqual(s['jobs'][1]['trigger'],'effort_review');self.assertEqual(len(s['effort_requests']),1)
        self.assertEqual(next(iter(s['owner_returns'].values()))['status'],'assessed')
        self.assertEqual(s['outcomes']['a']['goal_attainment'],'progress')

    def test_soft_review_point_does_not_extend_or_stop_hard_limit(self):
        def provider(s,j,emit,stop):
            if j.get('outcome_key'):stop.wait(4);raise InterruptedError('Original funded limit reached.')
            return report(coordination_disposition={'state':'deferred','reason':'Review saved partial evidence.',
                'wake_on':'A useful changed input.','wait_for':[],'references':self.refs,'goal_ids':['g1'],'economic_stop':{
                    'independent_work_considered':'The saved partial fixture and an unchanged local retry.',
                    'why_not_worthwhile':'Repeating this hard-limit fixture adds no evidence.'}})
        runtime=OutcomeRuntime(self.workspace,provider);self.addCleanup(runtime.close)
        runtime.submit('lamp','owner','A short bounded test.',outcome_key='a',effort_limit_seconds=2,
            effort_plan={**PLAN,'review_after_seconds':1})
        s=self.wait_for(lambda s:len(s['jobs'])==2 and all(j['status'] not in {'running','queued','stopping'} for j in s['jobs']))
        j=s['jobs'][0];self.assertTrue(j['effort_review_point_at']);self.assertTrue(j['hard_limit_reached'])
        self.assertEqual(j['effort_limit_seconds'],2);self.assertEqual(s['effort_accounts'][j['id']]['revision'],1)
