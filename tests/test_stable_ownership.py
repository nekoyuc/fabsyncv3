from copy import deepcopy
import threading

import test_parallel_execution as parallel
from test_web import WebFixture
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from test_outcomes import report
from fab_sync.web import outcomes, ownership
from fab_sync.web.framework import deliver_review
from fab_sync.web.outcome_contract import schema


class StableOwnershipTests(WebFixture):
    """Exercise new behavior through real project transactions and the runtime."""
    runtime=parallel.ParallelExecutionTests.runtime
    done=parallel.ParallelExecutionTests.done
    work=parallel.ParallelExecutionTests.work
    establish_plan=parallel.ParallelExecutionTests.establish_plan

    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            for key in ('alpha','beta'):
                outcomes.create(s,{'key':key,'title':'Useful '+key,'purpose':'Produce a useful result.',
                    'owner':key+' owner','success_criteria':'A saved result and its checks.',
                    'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']],'tags':[]},actor='Orchestrator')
        self.workspace.mutate('lamp',baseline)
        path=self.project/'artifacts/proof.txt';path.parent.mkdir(exist_ok=True);path.write_text('Recorded experiment and result.')
        self.refs=[{'kind':'artifact','target':'artifacts/proof.txt','label':'Executed check'}]

    def activity(self,key,status='ready',deps=(),waiting=''):
        return {'key':key,'title':'Deliver '+key,'status':status,'depends_on':list(deps),
                'waiting_for':waiting,'references':self.refs if status=='complete' else []}

    def workflow(self,*activities,revision=0):
        return {'expected_revision':revision,'activities':list(activities),
                'independent_work':'Proceed with the independent software check while the geometry input is unavailable.'}

    def proposal(self,**extra):
        return {'outcome_key':'alpha','expected_scope_revision':1,'options_exhausted':True,
                'reason':'The tested configurations cannot meet the assigned criterion within the fixed interface.',
                'alternatives':[{'option':'Original arrangement','conclusion':'The retained test demonstrates the interface limit.',
                                 'references':self.refs}],
                'changes':{'success_criteria':'A supported result using the revised agreed interface.'},**extra}

    def owner_job(self,s):
        return {'id':'owner-result','channel':'owner','outcome_key':'alpha','outcome_scope_revision':s['outcomes']['alpha']['scope_revision']}

    def test_owner_changes_workflow_without_changing_any_boundary(self):
        def save(s):
            before=ownership.boundary(s['outcomes']['alpha'])
            ownership.workflow(s,s['outcomes']['alpha'],self.workflow(self.activity('geometry','blocked',waiting='Exact motor mounting drawing.'),
                self.activity('software')),self.owner_job(s),self.project)
            return before
        before=self.workspace.mutate('lamp',save);s=self.workspace.snapshot('lamp');o=s['outcomes']['alpha']
        self.assertEqual(ownership.boundary(o),before);self.assertEqual(o['scope_revision'],1)
        self.assertEqual([a['key'] for a in ownership.runnable(o)],['software'])
        self.assertEqual(s['outcome_views'][0]['assigned_boundary'],before)

    def test_workflow_rejects_cycles_unknown_inputs_and_false_completion_atomically(self):
        for activities in [[self.activity('a',deps=['b']),self.activity('b',deps=['a'])],
                           [self.activity('a',deps=['unknown'])],
                           [self.activity('a','complete',deps=['b']),self.activity('b')],
                           [self.activity('a','blocked')]]:
            before=self.workspace.snapshot('lamp')
            with self.assertRaises(ValueError):
                self.workspace.mutate('lamp',lambda s:ownership.workflow(s,s['outcomes']['alpha'],self.workflow(*activities),self.owner_job(s),self.project))
            self.assertEqual(self.workspace.snapshot('lamp')['outcomes'],before['outcomes'])

    def test_workflow_stale_update_and_other_owner_rejected(self):
        self.workspace.mutate('lamp',lambda s:ownership.workflow(s,s['outcomes']['alpha'],self.workflow(self.activity('a')),self.owner_job(s)))
        with self.assertRaisesRegex(ValueError,'workflow changed'):
            self.workspace.mutate('lamp',lambda s:ownership.workflow(s,s['outcomes']['alpha'],self.workflow(self.activity('a')),self.owner_job(s)))
        with self.assertRaisesRegex(ValueError,'Only the assigned owner'):
            self.workspace.mutate('lamp',lambda s:ownership.workflow(s,s['outcomes']['alpha'],self.workflow(self.activity('a'),revision=1),{'outcome_key':'beta'}))

    def test_milestone_completion_is_not_goal_completion(self):
        def save(s):
            update={**report()['outcome_update'],'goal_attainment':'progress'}
            outcomes.report(s,report(outcome_update=update,workflow_update=self.workflow(self.activity('a','complete'),self.activity('b'))),self.owner_job(s),self.project)
        self.workspace.mutate('lamp',save);o=self.workspace.snapshot('lamp')['outcomes']['alpha']
        self.assertEqual(o['status'],'ready');self.assertEqual(o['goal_attainment'],'progress')
        self.establish_plan()
        with self.assertRaisesRegex(ValueError,'does not complete'):
            self.workspace.mutate('lamp',lambda s:__import__('fab_sync.web.coordination',fromlist=['apply_plan']).apply_plan(s,
                {'expected_revision':1,'summary':'Incorrect completion.','prerequisites':[],
                 'workstreams':[self.work(s,'alpha','complete'),self.work(s,'beta','active')]},
                {'id':'coordinator','channel':'orchestrator','started_at':'2099-01-01T00:00:00Z'}))

    def test_invalid_goal_claim_does_not_partially_save_workflow(self):
        s=self.workspace.snapshot('lamp');before=deepcopy(s['outcomes']['alpha'])
        with self.assertRaisesRegex(ValueError,'Provide saved evidence'):
            outcomes.report(s,report(outcome_update={**report()['outcome_update'],'goal_attainment':'achieved'},
                workflow_update=self.workflow(self.activity('a','complete'))),self.owner_job(s),self.project)
        self.assertEqual(s['outcomes']['alpha'],before)

    def test_independent_ready_work_continues_locally_with_original_budget(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if not j.get('outcome_key'):return report()
            self.assertEqual(j['outcome_key'],'alpha')
            if not j.get('continuation_of'):
                return report(outcome_update={**report()['outcome_update'],'goal_attainment':'progress'},
                    workflow_update=self.workflow(self.activity('drawing','blocked',waiting='Motor drawing.'),self.activity('software')))
            entered.set();release.wait(3)
            return report(outcome_update={**report()['outcome_update'],'goal_attainment':'achieved','references':self.refs},
                workflow_update=self.workflow(self.activity('software','complete'),revision=1))
        r=self.runtime(provider);r.submit('lamp','owner','Deliver alpha within existing authority.',outcome_key='alpha')
        self.assertTrue(entered.wait(3));s=self.workspace.snapshot('lamp');first,second=s['jobs']
        self.assertEqual(second['continuation_of'],first['id']);self.assertGreater(second['budget_used'],0)
        self.assertEqual(second['assigned_boundary'],first['assigned_boundary'])
        self.assertEqual(s['outcomes']['alpha']['scope_revision'],1)
        release.set();s=self.wait_for(lambda s:len(s['jobs'])==3 and self.done(s))
        self.assertEqual(len([j for j in s['jobs'] if j.get('outcome_key')=='alpha']),2);self.assertEqual(s['outcomes']['alpha']['goal_attainment'],'achieved')
        self.assertEqual(s['jobs'][-1]['trigger'],'owner_returns')

    def test_amendment_requires_exhaustion_evidence_and_actual_owner(self):
        for data in [self.proposal(options_exhausted=False),self.proposal(alternatives=[]),
                     self.proposal(alternatives=[{'option':'a','conclusion':'Unsupported.','references':[]}])]:
            with self.assertRaises(ValueError):
                self.workspace.mutate('lamp',lambda s:ownership.propose(s,data,self.owner_job(s),self.project))
        with self.assertRaisesRegex(ValueError,'only to its assigned'):
            self.workspace.mutate('lamp',lambda s:ownership.propose(s,self.proposal(),{'id':'other','outcome_key':'beta'},self.project))

    def prepare_proposal(self):
        return self.workspace.mutate('lamp',lambda s:ownership.propose(s,self.proposal(),self.owner_job(s),self.project))

    def test_proposal_preserves_goal_and_routes_once_to_assigner(self):
        before=self.workspace.snapshot('lamp')['outcomes']['alpha'];p=self.prepare_proposal();again=self.prepare_proposal()
        s=self.workspace.snapshot('lamp');self.assertEqual(p['id'],again['id'])
        self.assertEqual(s['outcomes']['alpha'],before);self.assertEqual(len(s['outcome_outbox']),1)
        self.assertEqual(s['outcome_outbox'][0]['trigger'],'outcome_amendment')

    def test_assigner_accepts_exact_proposal_without_changing_requirements(self):
        self.establish_plan();p=self.prepare_proposal();before=self.workspace.snapshot('lamp')
        data={'id':p['id'],'expected_scope_revision':1,'action':'accept','reason':'The evidence supports this explicit change.'}
        self.workspace.mutate('lamp',lambda s:ownership.review(s,data,{'id':'assigner','channel':'orchestrator'}))
        s=self.workspace.snapshot('lamp');self.assertEqual(s['outcomes']['alpha']['scope_revision'],2)
        self.assertEqual(s['requirements'],before['requirements']);self.assertEqual(s['outcomes']['beta'],before['outcomes']['beta'])
        self.assertEqual(s['coordination_plan']['revision'],2)
        self.workspace.mutate('lamp',lambda s:ownership.review(s,data,{'id':'retry','channel':'orchestrator'}))
        self.assertEqual(self.workspace.snapshot('lamp')['outcomes']['alpha']['scope_revision'],2)

    def test_owner_cannot_accept_proposal_and_stale_bases_reject(self):
        p=self.prepare_proposal();data={'id':p['id'],'expected_scope_revision':1,'action':'accept','reason':'Accept.'}
        with self.assertRaisesRegex(ValueError,'Only the assigner'):
            self.workspace.mutate('lamp',lambda s:ownership.review(s,data,self.owner_job(s)))
        self.workspace.action('lamp','outcome.edit',{'key':'alpha','expected_revision':1,'constraints':'Human updated the boundary.'})
        with self.assertRaisesRegex(ValueError,'boundary changed'):
            self.workspace.mutate('lamp',lambda s:ownership.review(s,data,{'channel':'orchestrator'}))

    def test_requirement_change_invalidates_goal_amendment(self):
        p=self.prepare_proposal()
        self.workspace.mutate('lamp',lambda s:s['requirements'][0].update(text='Changed accepted wording.'))
        with self.assertRaises(ValueError):
            self.workspace.mutate('lamp',lambda s:ownership.review(s,{'id':p['id'],'expected_scope_revision':1,
                'action':'accept','reason':'Stale.'},{'channel':'orchestrator'}))

    def test_amendment_review_and_stale_plan_roll_back_together(self):
        self.establish_plan();p=self.prepare_proposal();before=self.workspace.snapshot('lamp')
        packet=report(outcome_amendment_reviews=[{'id':p['id'],'expected_scope_revision':1,'action':'accept','reason':'Accept.'}],
            coordination_patches=[{'expected_revision':1,'summary':'Stale after amendment.','prerequisites':[],
                                   'workstreams':[self.work(before,'alpha','ready')]}])
        self.workspace.mutate('lamp',lambda s:deliver_review(s,packet,{'id':'coordinator','channel':'orchestrator'},self.project))
        s=self.workspace.snapshot('lamp');self.assertEqual(s['framework']['review_delivery']['status'],'blocked')
        self.assertEqual(s['outcomes'],before['outcomes']);self.assertEqual(s['outcome_amendments'][p['id']]['status'],'pending')

    def test_native_contract_exposes_distinct_goal_workflow_and_proposal_roles(self):
        owner=schema('designing')['properties'];assigner=schema('orchestrator')['properties']
        self.assertEqual(owner['outcome_amendment_reviews']['maxItems'],0)
        self.assertEqual(assigner['outcome_amendments']['maxItems'],0)
        self.assertIn('goal_attainment',owner['outcome_update']['anyOf'][0]['properties'])

    def test_runtime_proposal_shares_checkpoint_and_dismissal_preserves_goal(self):
        calls=[]
        def provider(s,j,*args):
            calls.append(j['trigger'])
            if j.get('outcome_key'):
                return report(status='blocked',outcome_update={**report()['outcome_update'],'goal_attainment':'unachievable'},
                              outcome_amendments=[self.proposal()],
                              coordination_issue={'kind':'scope_change','summary':'The exhausted alternatives require assigner review.','references':self.refs})
            p=next(iter(s['outcome_amendments'].values()))
            return report(outcome_amendment_reviews=[{'id':p['id'],'expected_scope_revision':1,
                'action':'dismiss','reason':'Retain the goal; do not authorize another attempt now.'}])
        before=self.workspace.snapshot('lamp')['outcomes']['alpha']['success_criteria']
        r=self.runtime(provider);r.submit('lamp','owner','Deliver the assigned result.',outcome_key='alpha',
            on_completion={'action':'orchestrator_review','reason':'Review the finished bounded assignment.'})
        s=self.wait_for(lambda s:len(s['jobs'])>=2 and self.done(s))
        self.assertEqual(len(s['jobs']),2);self.assertEqual(calls,['chat','outcome_amendment'])
        self.assertEqual(s['jobs'][0]['completion_handoff']['status'],'reviewed')
        self.assertEqual(s['outcomes']['alpha']['success_criteria'],before)
        self.assertEqual(s['outcomes']['alpha']['scope_revision'],1)

    def test_stale_proposal_can_be_dismissed_without_changing_current_goal(self):
        p=self.prepare_proposal()
        self.workspace.action('lamp','outcome.edit',{'key':'alpha','expected_revision':1,'constraints':'New human boundary.'})
        before=self.workspace.snapshot('lamp')['outcomes']['alpha']
        self.workspace.mutate('lamp',lambda s:ownership.review(s,{'id':p['id'],'expected_scope_revision':1,
            'action':'dismiss','reason':'Superseded by the newer human direction.'},{'channel':'orchestrator'}))
        s=self.workspace.snapshot('lamp');self.assertEqual(s['outcomes']['alpha'],before)
        self.assertEqual(s['outcome_amendments'][p['id']]['status'],'dismissed')

    def test_explicit_new_goal_does_not_inherit_earlier_achievement(self):
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].update(goal_attainment='achieved',status='complete'))
        self.workspace.action('lamp','outcome.edit',{'key':'alpha','expected_revision':1,'success_criteria':'A newly assigned result.'})
        o=self.workspace.snapshot('lamp')['outcomes']['alpha'];self.assertNotEqual(o.get('goal_attainment'),'achieved')
        self.assertEqual(o['history'][-1]['goal_attainment'],'achieved')

    def test_new_owner_evidence_invalidates_earlier_infeasibility_proposal(self):
        p=self.prepare_proposal()
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha']['assessments'].append({'job_id':'newer-owner-result'}))
        with self.assertRaisesRegex(ValueError,'newer owner result'):
            self.workspace.mutate('lamp',lambda s:ownership.review(s,{'id':p['id'],'expected_scope_revision':1,
                'action':'accept','reason':'Use the older conclusion.'},{'channel':'orchestrator'}))

    def test_acceptance_preserves_newer_presentation_tags(self):
        p=self.prepare_proposal()
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].update(tags=['New useful grouping']))
        self.workspace.mutate('lamp',lambda s:ownership.review(s,{'id':p['id'],'expected_scope_revision':1,
            'action':'accept','reason':'Accept only the proposed boundary change.'},{'channel':'orchestrator'}))
        self.assertEqual(self.workspace.snapshot('lamp')['outcomes']['alpha']['tags'],['New useful grouping'])

    def test_human_assigned_goal_returns_to_human_and_rejects_agent_approval(self):
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].update(assigner='human'))
        p=self.prepare_proposal();s=self.workspace.snapshot('lamp')
        self.assertEqual(s['outcome_outbox'],[]);self.assertEqual(len(s['decisions']),1)
        self.assertEqual(s['decisions'][0]['goal_amendment_id'],p['id'])
        with self.assertRaisesRegex(ValueError,'assigned by a human'):
            self.workspace.mutate('lamp',lambda s:ownership.review(s,{'id':p['id'],'expected_scope_revision':1,
                'action':'accept','reason':'Agent attempts to approve.'},{'channel':'orchestrator'}))
        self.workspace.action('lamp','outcome.amendment.review',{'id':p['id'],'expected_scope_revision':1,
            'decision':'accept','reason':'I accept this exact proposed boundary.'})
        s=self.workspace.snapshot('lamp');self.assertEqual(s['outcomes']['alpha']['scope_revision'],2)
        self.assertEqual(s['outcomes']['alpha']['assigner'],'human')
        self.assertEqual(s['decisions'][0]['request_state'],'resolved')
        self.assertEqual(s['outcome_outbox'][0]['trigger'],'goal_amendment_accepted')

    def test_unknown_legacy_assigner_requires_human_review_without_rewriting_record(self):
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].pop('assigner'))
        p=self.prepare_proposal();s=self.workspace.snapshot('lamp')
        self.assertEqual(p['assigner'],'human');self.assertNotIn('assigner',s['outcomes']['alpha'])
        self.assertEqual(s['outcome_outbox'],[])

    def test_human_amendment_cannot_be_resolved_as_a_routine_answer_or_request_update(self):
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].update(assigner='human'))
        p=self.prepare_proposal();s=self.workspace.snapshot('lamp');request=s['decisions'][0]
        r=self.runtime()
        with self.assertRaisesRegex(ValueError,'decision form'):
            r.answer_decisions('lamp',[{'id':request['id'],'revision':1,'answer':'accept'}],'free-text')
        from fab_sync.web.requests import apply_updates
        with self.assertRaisesRegex(ValueError,'assigning authority'):
            self.workspace.mutate('lamp',lambda s:apply_updates(s,[{'id':request['id'],'action':'resolve',
                'expected_revision':1,'expected_response_at':'','reason':'Close without deciding.',
                'references':[]}],{'id':'owner','channel':'owner','outcome_key':'alpha'}))
        self.assertEqual(self.workspace.snapshot('lamp')['outcome_amendments'][p['id']]['status'],'pending')

    def test_stopped_project_human_acceptance_does_not_restart_work(self):
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].update(assigner='human'))
        p=self.prepare_proposal();r=self.runtime();r.stop_project('lamp')
        self.workspace.action('lamp','outcome.amendment.review',{'id':p['id'],'expected_scope_revision':1,
            'decision':'accept','reason':'Accept scope, retaining the stopped project.'})
        s=self.workspace.snapshot('lamp');self.assertEqual(s['jobs'],[]);self.assertEqual(s['outcome_outbox'],[])
        self.assertEqual(s['project_control']['last_action'],'stop')
        self.workspace.mutate('lamp',lambda s:s['project_control'].update(last_action='message'))
        self.workspace.action('lamp','outcome.amendment.review',{'id':p['id'],'expected_scope_revision':1,
            'decision':'accept','reason':'Accept scope, retaining the stopped project.'})
        self.assertEqual(self.workspace.snapshot('lamp')['outcome_outbox'],[])

    def test_regrouping_does_not_change_goal_authority_revision_or_workflow(self):
        self.workspace.mutate('lamp',lambda s:ownership.workflow(s,s['outcomes']['alpha'],
            self.workflow(self.activity('software')),self.owner_job(s)))
        before=self.workspace.snapshot('lamp')['outcomes']['alpha']
        self.workspace.action('lamp','outcome.edit',{'key':'alpha','expected_revision':1,'tags':['New grouping']})
        o=self.workspace.snapshot('lamp')['outcomes']['alpha']
        self.assertEqual(o,{**before,'tags':['New grouping']})

    def test_human_goal_checkpoint_names_human_review_without_a_central_model_turn(self):
        self.workspace.mutate('lamp',lambda s:s['outcomes']['alpha'].update(assigner='human'))
        r=self.runtime(lambda *args:report(status='blocked',outcome_update={**report()['outcome_update'],
            'goal_attainment':'unachievable'},outcome_amendments=[self.proposal()]))
        r.submit('lamp','owner','Deliver the human-assigned goal.',outcome_key='alpha')
        s=self.wait_for(self.done);self.assertEqual(len(s['jobs']),1)
        self.assertNotIn('completion_handoff',s['jobs'][0])
        view=s['outcome_views'][0]['completion_review'];self.assertEqual(view['owner'],'Human assigner')
        from fab_sync.web.completion import summary
        self.assertEqual(summary(s)['state'],'waiting');self.assertIn('your goal-amendment',summary(s)['label'])
        self.assertEqual(len(s['decisions']),1);self.assertEqual(s['outcome_outbox'],[])


