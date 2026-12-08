"""A legitimate accepted-scope change has a safe, autonomous recovery path."""
from copy import deepcopy

from test_web import WebFixture
import test_effort_policy as funding
from framework_fixture import aligned_fixture
import test_v3_stage1 as stage1
from fab_sync.web import effort, effort_scope, scope, outcomes
from fab_sync.web.workspace import Workspace
from fab_sync.web.v3_protocol import normalize, schema


class EffortScopeTests(WebFixture):
    seed_account = funding.EffortPolicyTests.seed_account
    runtime = stage1.Stage1Tests.runtime
    settled = stage1.Stage1Tests.settled

    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def seed(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            outcomes.create(s,{'key':'a','title':'Useful result','purpose':'Deliver useful work.',
                'success_criteria':'A saved and checked result.','owner':'Owner A',
                'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']]},actor='Orchestrator')
        self.workspace.mutate('lamp',seed)
        (self.project/'proof.txt').write_text('Saved partial result and checks.')
        self.refs=[{'kind':'artifact','target':'proof.txt','label':'Saved evidence'}]
        self.seed_account()
        def change(s):
            # An accepted initial framework now replaces pre-alignment exploration context.
            s['framework']['revision'] += 1
            s['framework']['aligned_revision'] = s['framework']['revision']
            s['framework']['content']['scope'] = 'Accepted digital preparation; no physical operations.'
        self.workspace.mutate('lamp', change)

    def raw(self):
        return self.workspace.mutate('lamp', lambda s:deepcopy(s))

    def payload(self, state=None):
        state = state or self.raw()
        view = effort_scope.preview(state, 'owner')
        return {'account_id':'owner','expected_revision':1,'expected_preview_token':view['preview_token'],
                'reason':'Reassess retained exploration against the accepted project boundary.',
                'compatibility_review':'Retained work is digital preparation under the unchanged owner goal and exclusions. '
                    'It is not evidence of physical performance and confers no operating authority.',
                'references':deepcopy(self.refs)}

    def apply(self, state=None, data=None, job=None):
        state = state if state is not None else self.raw()
        return effort_scope.apply(state, data or self.payload(state), job or {'id':'assigner','channel':'orchestrator'}, self.project)

    def test_repair_preserves_accounting_history_sessions_and_old_report_scope(self):
        before=self.raw();after=deepcopy(before)
        with self.assertRaisesRegex(ValueError,'affected project'):effort.check_scope(after,after['effort_accounts']['owner'])
        receipt=self.apply(after)
        effort.check_scope(after,after['effort_accounts']['owner'])
        account=after['effort_accounts']['owner'];old=before['effort_accounts']['owner']
        self.assertEqual(account['revision'],2)
        self.assertEqual(account['history'][-1],{k:v for k,v in old.items() if k!='history'})
        for key in old.keys()-{'history','revision','framework_revision','scope_binding'}:
            self.assertEqual(account[key],old[key],key)
        for key in before.keys()-{'effort_accounts','activity'}:self.assertEqual(after[key],before[key],key)
        self.assertEqual(receipt['consumed_seconds'],40)
        self.assertEqual(receipt['remaining_seconds'],20)
        self.assertFalse(receipt['funding_changed']);self.assertFalse(receipt['dispatch_created'])
        self.assertEqual(account['scope_binding'],scope.binding(after,after['outcomes']['a']))
        carry={};self.assertTrue(effort.carry(after,carry,after['jobs'][0]))
        self.assertEqual(carry['effort_limit_seconds'],60);self.assertEqual(carry['effort_account_revision'],2)

    def test_stale_account_scope_and_consumption_are_rejected_without_mutation(self):
        before=self.raw();data=self.payload(before)
        for change in (lambda s:s['effort_accounts']['owner'].update(revision=2),
                       lambda s:s['effort_accounts']['owner'].update(authorized_total_seconds=100),
                       lambda s:s['jobs'][0].update(budget_used=11),
                       lambda s:s['framework']['content'].update(scope='Another accepted boundary')):
            with self.subTest(change=change):
                altered=deepcopy(before);change(altered);saved=deepcopy(altered)
                with self.assertRaisesRegex(ValueError,'changed'):self.apply(altered,data)
                self.assertEqual(altered,saved)

    def test_live_pending_and_unsettled_owner_work_is_rejected(self):
        baseline=self.raw();data=self.payload(baseline)
        for change in [lambda s,status=status:s['jobs'][0].update(status=status) for status in effort.LIVE]+[
            lambda s:s['jobs'][0].update(execution_unsettled=True),
            lambda s:s.setdefault('outcome_outbox',[]).append({'outcome_key':'a','status':'pending'})]:
            altered=deepcopy(baseline);change(altered)
            with self.assertRaisesRegex(ValueError,'settled'):self.apply(altered,data)

    def test_unaccepted_scope_and_changed_authority_cannot_be_rebound(self):
        baseline=self.raw();data=self.payload(baseline)
        for change in (lambda s:s['framework'].update(aligned_revision=None),
                       lambda s:s['framework'].update(proposal={'pending':True}),
                       lambda s:s['framework'].update(needs_coordination_review=True),
                       lambda s:s['outcomes']['a'].update(constraints='New physical operation authority'),
                       lambda s:s['framework']['content']['goals'][0].update(outcome='Weakened goal'),
                       lambda s:s['requirements'][0].update(text='Changed requirement')):
            altered=deepcopy(baseline);change(altered);saved=deepcopy(altered)
            with self.assertRaises(ValueError):self.apply(altered,data)
            self.assertEqual(altered,saved)

    def test_only_orchestrator_can_reconcile_and_evidence_is_required(self):
        baseline=self.raw()
        for job in ({'id':'self','channel':'owner','outcome_key':'a'},{'id':'guide','channel':'guide'}):
            with self.assertRaisesRegex(ValueError,'orchestrator'):self.apply(deepcopy(baseline),job=job)
        for changes in ({'references':[]},{'compatibility_review':''},
                        {'references':[{'kind':'artifact','target':'missing.txt','label':'Missing'}]}):
            altered=deepcopy(baseline)
            with self.assertRaises((ValueError,FileNotFoundError)):self.apply(altered,{**self.payload(baseline),**changes})
            self.assertEqual(altered,baseline)

    def test_protocol_and_context_expose_exact_orchestrator_action(self):
        s=self.raw();data=self.payload(s)
        report=stage1.report(stage1.action('reconcile_effort_scope',**data))
        self.assertEqual(normalize(report,{'channel':'orchestrator'})['v3_effort_scope_reconciliations'],[data])
        with self.assertRaisesRegex(ValueError,'unavailable'):normalize(report,{'channel':'owner'})
        offered={a['properties']['kind']['enum'][0] for a in schema('orchestrator')['properties']['actions']['items']['anyOf']}
        self.assertIn('reconcile_effort_scope',offered)
        view=effort.context(s)['accounts'][0]['scope_reconciliation']
        self.assertEqual(view['preview_token'],data['expected_preview_token'])
        self.apply(s,data)
        self.assertEqual(effort.context(s)['accounts'][0]['scope_reconciliation'],{'changes_required':False})

    def test_exact_preview_is_unchanged_by_file_display_annotations(self):
        self.workspace.mutate('lamp',lambda s:s['effort_accounts']['owner'].update(references=deepcopy(self.refs)))
        raw=self.raw();view=self.workspace.snapshot('lamp')
        self.assertEqual(self.payload(raw),self.payload(view))

    def test_repair_keeps_restrictions_and_can_precede_separate_funding(self):
        s=self.raw();account=s['effort_accounts']['owner']
        account.update(restricted_stage='estimate_only',restricted_cumulative_limit_seconds=50,max_turn_seconds=10)
        before=deepcopy(account);self.apply(s)
        for key in ('restricted_stage','restricted_cumulative_limit_seconds','max_turn_seconds','policy'):
            self.assertEqual(account[key],before[key])
        effort.review(s,{'effort_revisions':[{'task_id':'owner','expected_revision':2,
            'authorized_total_seconds':100,'reason':'Saved checks justify finishing the digital result.',
            'remaining_work':'Complete the final offline checks.','references':self.refs}]},
            {'id':'assigner','channel':'orchestrator'},self.project)
        self.assertEqual(account['revision'],3)
        self.assertEqual(account['consumed_at_decision'],40)
        self.assertEqual(account['restricted_stage'],'estimate_only')

    def test_runtime_repair_and_continuation_share_atomic_delivery(self):
        calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['channel'])
            if j['channel']=='orchestrator':
                if s['effort_accounts']['owner']['revision']==2:
                    return stage1.report(stage1.action('dispose_project',state='deferred',
                        reason='Retained work continued successfully; preserve the remaining evidence gap.',
                        wake_on='New useful evidence.',wait_for=[],references=self.refs,goal_ids=['g1'],economic_stop=stage1.economic_stop()))
                assignment=stage1.assign('a',continues='owner')
                return stage1.report(stage1.action('reconcile_effort_scope',**self.payload(s)),assignment)
            return stage1.report(stage1.update(attained='progress',refs=self.refs),
                stage1.action('report_issue', kind='missing_dependency', activity_key='outcome',
                    recipient='orchestrator', decision_or_input='Identify an available representative specimen.',
                    summary='The saved digital check is done and the remaining check needs a specimen.',
                    references=self.refs))
        runtime=self.runtime(provider)
        coordinator=runtime.submit('lamp','orchestrator','Reassess scope and continue the same owner.')
        s=self.wait_for(lambda s:self.settled(s))
        j=next(j for j in s['jobs'] if j['id']==coordinator['id'])
        self.assertEqual(j['status'],'complete',j.get('error'))
        new=next(j for j in s['jobs'] if j.get('outcome_key')=='a' and j['id']!='owner')
        self.assertEqual(new['effort_account_id'],'owner')
        self.assertEqual(new['effort_account_revision'],2)
        self.assertEqual(new['budget_used'],40)
        self.assertEqual(new['effort_limit_seconds'],60)
        self.assertEqual(calls[:2],['orchestrator','owner'])
        self.assertEqual(calls.count('owner'),1)

    def test_standalone_scope_repair_finishes_without_execution_or_coordination_nudge(self):
        before=self.raw();calls=[]
        def provider(s,j,emit,stop):
            calls.append(j['id'])
            return stage1.report(stage1.action('reconcile_effort_scope',**self.payload(s)))
        runtime=self.runtime(provider)
        coordinator=runtime.submit('lamp','orchestrator','Reconcile only this account scope.',trigger='chat')
        after=self.wait_for(self.settled)
        job=next(j for j in after['jobs'] if j['id']==coordinator['id'])
        self.assertEqual(job['status'],'complete',job.get('error'))
        self.assertEqual(calls,[coordinator['id']])
        self.assertEqual(len(after['jobs']),len(before['jobs'])+1)
        self.assertEqual(after.get('outcome_outbox'),before.get('outcome_outbox'))
        self.assertEqual(after.get('coordination_disposition'),before.get('coordination_disposition'))

    def test_scope_reassessment_cannot_hide_an_unsettled_owner_return(self):
        from fab_sync.web import communications
        s=self.raw();j={'id':'review','channel':'orchestrator','trigger':'outcome_return','return_message_ids':[]}
        result=normalize(stage1.report(stage1.action('reconcile_effort_scope',**self.payload(s))),j)
        communications.finish(s,result,j)
        self.assertTrue(any(d['trigger']=='communication_repair' for d in s['outcome_outbox']))

    def test_invalid_later_action_cannot_partially_repair_accounts(self):
        s=self.raw();runtime=self.runtime(lambda *a:None)
        # An invalid second reassessment fails on the candidate, leaving the live workspace untouched.
        job={'id':'check','channel':'orchestrator','framework_revision':s['framework']['revision']}
        def prepare(state):state['jobs'].append(deepcopy(job))
        self.workspace.mutate('lamp',prepare);s=self.raw()
        result=normalize(stage1.report(stage1.action('reconcile_effort_scope',**self.payload(s)),
            stage1.action('reconcile_effort_scope',**{**self.payload(s),'account_id':'missing'})),job)
        with self.assertRaises(ValueError):runtime._validate_semantics(s,result,job)
        self.assertEqual(self.raw()['effort_accounts']['owner']['revision'],1)
