from copy import deepcopy
from datetime import datetime,timezone,timedelta
import json
import threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch

from test_web import WebFixture
from test_outcomes import report
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace,now
from fab_sync.web import administrative_actions as actions,effort,outcomes,requests
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.server import WebServer


class AdministrativeActionTests(WebFixture):
    def setUp(self):
        super().setUp();(self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        self.proof=self.project/'artifacts/proof.txt';self.proof.write_text('Verified external result; no executed assertion bodies.')
        self.refs=[{'kind':'artifact','target':'artifacts/proof.txt','label':'Verified external evidence'}]
        def seed(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
            row=outcomes.create(s,{'key':'result','title':'An ordinary project result','purpose':'Deliver a useful result.',
                'owner':'Original owner','success_criteria':'Inspect actual evidence.',
                'goal_ids':['g1'],'requirement_ids':[s['requirements'][0]['id']]})
            row.update(session_id='original-session',exists='Only queue acceptance is known.',changed='Awaiting a result.',
                status='deferred',goal_attainment='progress',workflow={'revision':1,'activities':[
                    {'key':'check','title':'Validate the candidate','status':'blocked','depends_on':[],
                     'waiting_for':'Awaiting return.','references':self.refs}]})
            moment=datetime.now(timezone.utc)
            from fab_sync.web.requirement_amendments import bindings
            from fab_sync.web.ownership import boundary
            job={'id':'original-task','outcome_key':'result','channel':'owner','status':'complete',
                'outcome_scope_revision':1,'framework_revision':1,'assigned_boundary':boundary(row),
                'requirement_tokens':bindings(s,row),'effort_limit_seconds':60,'budget_used':10,
                'started_at':(moment-timedelta(seconds=30)).isoformat(),'finished_at':moment.isoformat()}
            effort.initialize(s,job,{'purpose':'initial_allowance','reason':'Initial work.',
                'estimate':{'remaining_min_seconds':20,'remaining_max_seconds':60,'confidence':'medium','basis':'Known gaps.'},
                'revision_ceiling_seconds':120,'review_after_seconds':0},10800)
            s['jobs'].append(job)
            q=requests.create(s,{'authority_area':'material_scope','headline':'Change the explicit client effort bound?','summary':'Raise the explicit client limit to 180 seconds.',
                'detail':'Digital work only; no printing or devices.','options':['Approve180','Defer']},'orchestrator')
            requests.record_response(s,q,'Approve180',revision=1)
            self.approval=q['responses'][-1]['id']
            requests.revise(s,q,{'headline':'Apply the approved grant','summary':'Return the receipt.'},'Approval accepted.')
            self.request_id=q['id']
            s['connector_submissions']={'existing':{'reserved_seconds':20,'state':'terminal'}}
        self.workspace.mutate('lamp',seed)

    def operation(self,kind='effort_grant'):
        common={'kind':kind,'outcome_key':'result','reason':'Apply the reviewed evidence and preserve the original boundary.','references':self.refs}
        if kind=='effort_grant':return {**common,'account_id':'original-task','authorized_total_seconds':180,
            'revision_ceiling_seconds':180,'stage':'Digital design only; no printing, devices or purchases.','clear_estimate_only':False}
        return {**common,'exists':'A terminal external result was received.','changed':'Setup failed; no assertion bodies ran.',
            'uncertainties':['Successful validation remains unverified.'],
            'workflow_notes':[{'activity_key':'check','waiting_for':'Received an environment-blocked result; a permitted successor is required.'}]}

    def prepare(self,kind='effort_grant',prior=True):
        data={'request_id':self.request_id,'expected_request_revision':2,'operation':self.operation(kind)}
        if prior:data['approved_response_id']=self.approval
        return self.workspace.mutate('lamp',lambda s:actions.prepare(s,data,self.project,allow_prior_approval=True))

    def apply(self,action,**kwargs):
        return self.workspace.mutate('lamp',lambda s:actions.apply(s,action['id'],action['proposal_digest'],self.project,
            adopt_prior_approval=True,**kwargs))

    def raw(self):return self.workspace.mutate('lamp',lambda s:deepcopy(s))

    def runtime(self):
        r=OutcomeRuntime(self.workspace,lambda *args:report());self.addCleanup(r.close);return r

    def test_generic_higher_ceiling_grant_preserves_owner_consumption_and_reservation(self):
        action=self.prepare();before=self.raw();receipt=self.apply(action);after=self.raw()
        a=after['effort_accounts']['original-task']
        self.assertEqual((a['revision'],a['authorized_total_seconds'],a['policy']['revision_ceiling_seconds']),(2,180,180))
        self.assertAlmostEqual(receipt['consumed_seconds'],40);self.assertAlmostEqual(receipt['effective_remaining_seconds'],140)
        self.assertEqual(receipt['approval_response_id'],self.approval);self.assertFalse(receipt['dispatch_created'])
        for field in ('jobs','outcomes','connector_submissions'):self.assertEqual(before[field],after[field])
        self.assertEqual(a['history'][-1],{k:v for k,v in before['effort_accounts']['original-task'].items() if k!='history'})
        carried={};self.assertTrue(effort.carry(after,carried,after['jobs'][0]))
        self.assertEqual(carried['effort_limit_seconds'],180)

    def test_repeat_apply_returns_exact_receipt_after_later_activity(self):
        action=self.prepare();receipt=self.apply(action)
        self.workspace.mutate('lamp',lambda s:s['jobs'].append({**deepcopy(s['jobs'][0]),'id':'later','status':'running'}))
        self.assertEqual(self.apply(action),receipt)
        self.assertEqual(self.workspace.snapshot('lamp')['effort_accounts']['original-task']['revision'],2)

    def test_same_prior_approval_cannot_fund_twice_under_a_new_proposal(self):
        action=self.prepare();self.apply(action)
        data={'request_id':self.request_id,'expected_request_revision':2,'approved_response_id':self.approval,
            'operation':{**self.operation(),'authorized_total_seconds':240,'revision_ceiling_seconds':240}}
        second=self.workspace.mutate('lamp',lambda s:actions.prepare(s,data,self.project,allow_prior_approval=True))
        with self.assertRaisesRegex(ValueError,'already funded'):self.apply(second)
        self.assertEqual(self.workspace.snapshot('lamp')['effort_accounts']['original-task']['authorized_total_seconds'],180)

    def test_historical_funding_approval_is_also_protected_from_duplicate_grant(self):
        self.workspace.mutate('lamp',lambda s:s.update(motion_work_funding={'old':{'approval':{'id':self.approval}}}))
        action=self.prepare()
        with self.assertRaisesRegex(ValueError,'already funded'):self.apply(action)

    def test_explicit_prior_approval_adoption_is_required_and_not_available_to_reports(self):
        action=self.prepare()
        with self.assertRaisesRegex(ValueError,'Explicitly confirm'):
            self.workspace.mutate('lamp',lambda s:actions.apply(s,action['id'],action['proposal_digest'],self.project))
        with self.assertRaisesRegex(ValueError,'Only an administrator'):
            self.workspace.mutate('lamp',lambda s:actions.prepare(s,{'request_id':self.request_id,'expected_request_revision':2,
                'operation':self.operation(),'approved_response_id':self.approval},self.project))

    def test_live_work_pending_delivery_and_stale_guards_prevent_application(self):
        action=self.prepare();baseline=self.raw()
        changes=[lambda s:s['jobs'].append({'id':'active','outcome_key':'result','status':'running'}),
            lambda s:s['jobs'][0].update(execution_unsettled=True),
            lambda s:s.setdefault('outcome_outbox',[]).append({'id':'pending','outcome_key':'result','status':'pending'}),
            lambda s:s['framework'].update(revision=2),
            lambda s:s['outcomes']['result'].update(session_id='different'),
            lambda s:s['outcomes']['result'].update(scope_revision=2),
            lambda s:s['effort_accounts']['original-task'].update(revision=9),
            lambda s:s['jobs'][0].update(budget_used=11),
            lambda s:s['requirements'][0].update(text='Changed scope'),
            lambda s:next(q for q in s['decisions'] if q['id']==self.request_id).update(request_revision=3),
            lambda s:next(q for q in s['decisions'] if q['id']==self.request_id)['responses'].append({'id':'new','actor':'Human','revision':2,'answer':'Wait'})]
        for change in changes:
            state=deepcopy(baseline);change(state);before=deepcopy(state)
            with self.subTest(change=change),self.assertRaises(ValueError):
                actions.apply(state,action['id'],action['proposal_digest'],self.project,adopt_prior_approval=True)
            self.assertEqual(state,before)

    def test_changed_evidence_and_wrong_digest_reject_without_grant(self):
        action=self.prepare();self.proof.write_text('Changed evidence')
        with self.assertRaisesRegex(ValueError,'evidence changed'):self.apply(action)
        with self.assertRaisesRegex(ValueError,'exact saved'):
            self.workspace.mutate('lamp',lambda s:actions.apply(s,action['id'],'wrong',self.project,adopt_prior_approval=True))
        self.assertEqual(self.workspace.snapshot('lamp')['effort_accounts']['original-task']['revision'],1)

    def test_assessment_projects_current_facts_and_activity_reason_preserving_owner_report(self):
        action=self.prepare('outcome_assessment',prior=False);before=self.raw();receipt=self.apply(action)
        after=self.raw();snapshot=self.workspace.snapshot('lamp');row=snapshot['outcomes']['result']
        self.assertEqual(after['outcomes']['result']['exists'],before['outcomes']['result']['exists'])
        self.assertEqual(row['exists'],'A terminal external result was received.')
        self.assertEqual(row['owner_report']['exists'],before['outcomes']['result']['exists'])
        self.assertEqual(row['status'],'deferred');self.assertEqual(row['goal_attainment'],'progress')
        self.assertEqual(row['scope_revision'],1);self.assertTrue(row['record_assessment']['current'])
        self.assertEqual(after['outcomes']['result']['workflow'],before['outcomes']['result']['workflow'])
        self.assertIn('environment-blocked',row['workflow']['activities'][0]['waiting_for'])
        self.assertEqual(row['workflow']['activities'][0]['status'],'blocked')
        self.assertEqual(before['jobs'],after['jobs']);self.assertEqual(before['effort_accounts'],after['effort_accounts'])
        # Reading an already projected snapshot must never overwrite the original.
        read=actions.read(snapshot,action['id'])
        self.assertEqual(read['current_readback']['owner_report']['exists'],before['outcomes']['result']['exists'])
        self.assertEqual(receipt['preserved_status'],'deferred')

    def test_new_owner_report_supersedes_assessment_but_coordination_does_not(self):
        action=self.prepare('outcome_assessment',prior=False);self.apply(action)
        self.workspace.mutate('lamp',lambda s:s['outcomes']['result'].update(next_step='A newer coordination decision.'))
        s=self.workspace.snapshot('lamp');self.assertTrue(s['outcomes']['result']['record_assessment']['current'])
        self.assertEqual(s['outcomes']['result']['next_step'],'A newer coordination decision.')
        self.workspace.mutate('lamp',lambda s:s['outcomes']['result'].update(exists='New owner evidence.',updated_at=now()))
        row=self.workspace.snapshot('lamp')['outcomes']['result']
        self.assertEqual(row['exists'],'New owner evidence.');self.assertFalse(row['record_assessment']['current'])
        self.assertEqual(len(row['record_assessment_history']),1)

    def test_action_and_verified_reply_commit_atomically_and_export_receipt_once(self):
        action=self.prepare(prior=False);runtime=self.runtime();runtime.pause_project('lamp')
        data={'proposal_digest':action['proposal_digest']}
        with patch('fab_sync.web.requests.record_response',side_effect=ValueError('Reply guard failed')):
            with self.assertRaisesRegex(ValueError,'Reply guard'):runtime.apply_administrative_action('lamp',action['id'],data)
        s=self.workspace.snapshot('lamp');self.assertEqual(s['effort_accounts']['original-task']['revision'],1)
        self.assertEqual(s['administrative_actions'][action['id']]['status'],'proposed')
        result=runtime.apply_administrative_action('lamp',action['id'],data)
        s=self.workspace.snapshot('lamp');q=next(q for q in s['decisions'] if q['id']==self.request_id)
        self.assertEqual(q['responses'][-1]['verified_action_receipt']['id'],action['id'])
        self.assertEqual(s['jobs'][-1]['channel'],'orchestrator');self.assertEqual(s['jobs'][-1]['status'],'held')
        path=self.project/result['receipt']['artifact_path'];self.assertTrue(path.is_file());body=path.read_bytes()
        self.assertEqual(runtime.apply_administrative_action('lamp',action['id'],data),result)
        self.assertEqual(path.read_bytes(),body);self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),2)

    def test_claiming_applied_without_receipt_is_rejected_but_deferral_is_allowed(self):
        action=self.prepare();runtime=self.runtime();runtime.pause_project('lamp')
        with self.assertRaisesRegex(ValueError,'verified receipt'):
            runtime.answer_decisions('lamp',[{'id':self.request_id,'revision':2,'answer':'Applied'}],'false-claim')
        q=next(q for q in self.workspace.snapshot('lamp')['decisions'] if q['id']==self.request_id)
        self.assertEqual(q['request_state'],'needs_input')
        runtime.answer_decisions('lamp',[{'id':self.request_id,'revision':2,'answer':'Defer the action.'}],'defer')
        with self.assertRaises(ValueError):self.apply(action)

    def test_owner_or_arbitrary_fields_cannot_be_smuggled_into_assessment(self):
        for field in ('owner','session_id','goal_attainment','status','next_step','effort_limit_seconds'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                self.workspace.mutate('lamp',lambda s:actions.prepare(s,{'request_id':self.request_id,
                    'expected_request_revision':2,'operation':{**self.operation('outcome_assessment'),field:'unauthorized'}},self.project))


    def test_release_of_estimate_only_stage_requires_explicit_reviewed_operation(self):
        self.workspace.mutate('lamp',lambda s:s['effort_accounts']['original-task'].update(
            restricted_stage='estimate_only',restricted_cumulative_limit_seconds=60,max_turn_seconds=30))
        with self.assertRaisesRegex(ValueError,'explicitly authorize'):self.prepare()
        data={'request_id':self.request_id,'expected_request_revision':2,'operation':{**self.operation(),'clear_estimate_only':True}}
        approved=self.workspace.mutate('lamp',lambda s:actions.prepare(s,data,self.project))
        receipt=self.apply(approved)
        account=self.workspace.snapshot('lamp')['effort_accounts']['original-task']
        self.assertTrue(receipt['cleared_estimate_only']);self.assertNotIn('restricted_stage',account)
        self.assertEqual(account['history'][-1]['restricted_stage'],'estimate_only')

    def test_read_projection_does_not_invalidate_account_or_approval_guards(self):
        self.workspace.mutate('lamp',lambda s:s['effort_accounts']['original-task'].update(references=self.refs))
        action=self.prepare();raw=self.raw();view=self.workspace.snapshot('lamp')
        self.assertIn('file_key',view['effort_accounts']['original-task']['references'][0])
        self.assertNotIn('file_key',raw['effort_accounts']['original-task']['references'][0])
        self.assertFalse(actions.read(raw,action['id'])['stale'])
        self.assertFalse(actions.read(view,action['id'])['stale'])
        self.assertEqual(view['decisions'][-1]['administrative_action']['id'],action['id'])
        self.apply(action)

    def test_additional_allowance_freezes_arithmetic_and_preserves_spent_time(self):
        def seed(s):
            a=s['effort_accounts']['original-task'];a.update(authorized_total_seconds=7078)
            a['policy']['revision_ceiling_seconds']=7078
            s['jobs'][0].update(budget_used=6931.748743,effort_limit_seconds=7078)
        self.workspace.mutate('lamp',seed)
        op=self.operation();op.pop('authorized_total_seconds');op.pop('revision_ceiling_seconds')
        op.update(grant_mode='additional',additional_seconds=10800)
        data={'request_id':self.request_id,'expected_request_revision':2,'operation':op,'approved_response_id':self.approval}
        action=self.workspace.mutate('lamp',lambda s:actions.prepare(s,data,self.project,allow_prior_approval=True))
        self.assertEqual(action['operation']['base_authorized_total_seconds'],7078)
        self.assertEqual(action['operation']['authorized_total_seconds'],17878)
        receipt=self.apply(action)
        self.assertEqual(receipt['additional_seconds'],10800)
        self.assertAlmostEqual(receipt['consumed_seconds'],6961.748743)
        self.assertAlmostEqual(receipt['effective_remaining_seconds'],10916.251257)
        self.assertEqual(receipt['session_id'],'original-session')

    def test_unfundable_proposal_fails_before_replacing_current_proposal(self):
        action=self.prepare();before=self.raw()
        op={**self.operation(),'authorized_total_seconds':90000,'revision_ceiling_seconds':90000}
        with self.assertRaisesRegex(ValueError,'configured account limit'):
            actions.prepare(before,{'request_id':self.request_id,'expected_request_revision':2,'operation':op},self.project)
        self.assertEqual(before['administrative_actions'],self.raw()['administrative_actions'])
        self.assertFalse(actions.read(self.workspace.snapshot('lamp'),action['id'])['stale'])

    def test_request_refresh_and_response_retire_pending_actions_into_history(self):
        action=self.prepare()
        self.workspace.mutate('lamp',lambda s:requests.revise(s,s['decisions'][-1],
            {'proposed_action':None},'This proposal is obsolete.'))
        q=self.workspace.snapshot('lamp')['decisions'][-1]
        self.assertNotIn('administrative_action',q);self.assertNotIn('administrative_action_id',q)
        self.assertEqual(q['historical_administrative_actions'][0]['status'],'superseded')
        self.assertEqual(q['historical_administrative_actions'][0]['id'],action['id'])
        data={'request_id':self.request_id,'expected_request_revision':3,'operation':self.operation()}
        new=self.workspace.mutate('lamp',lambda s:actions.prepare(s,data,self.project))
        self.workspace.mutate('lamp',lambda s:requests.record_response(s,s['decisions'][-1],'Defer.',revision=3))
        self.assertEqual(self.raw()['administrative_actions'][new['id']]['status'],'superseded')

    def test_legacy_stale_pointer_is_history_without_mutating_saved_action(self):
        action=self.prepare()
        self.workspace.mutate('lamp',lambda s:s['decisions'][-1].update(request_revision=3,proposed_action=None))
        q=self.workspace.snapshot('lamp')['decisions'][-1]
        self.assertNotIn('administrative_action',q)
        self.assertTrue(q['historical_administrative_actions'][0]['stale'])
        self.assertEqual(self.raw()['administrative_actions'][action['id']],action)

    def test_verified_grant_settles_the_latest_pending_effort_request(self):
        self.workspace.mutate('lamp',lambda s:s.setdefault('effort_requests',{}).update({
            'original-task':{'task_id':'original-task','account_id':'original-task','status':'pending'}}))
        action=self.prepare();receipt=self.apply(action)
        state=self.workspace.snapshot('lamp');pending=state['effort_requests']['original-task']
        self.assertEqual(pending['status'],'revised');self.assertEqual(pending['funding_record_id'],receipt['id'])
        self.assertFalse(effort.context(state)['pending_requests'])

    def test_assigner_report_prepares_exact_action_but_never_applies_it(self):
        from fab_sync.web.framework import deliver_review
        packet=report(decisions=[{'authority_area':'personal_preference','headline':'Review a reusable effort grant','summary':'Review the exact proposed allowance.',
            'detail':'Digital work only.','options':[],'proposed_action':self.operation()}])
        self.workspace.mutate('lamp',lambda s:deliver_review(s,packet,
            {'id':'assigner-report','channel':'orchestrator','framework_revision':1},self.project))
        state=self.workspace.snapshot('lamp');q=state['decisions'][-1]
        self.assertEqual(q['administrative_action']['status'],'proposed')
        self.assertEqual(actions.canonical(q['instruction_history'][0]['proposed_action']),self.operation())
        self.assertEqual(state['effort_accounts']['original-task']['authorized_total_seconds'],60)
        before=len(state['decisions'])
        self.workspace.mutate('lamp',lambda s:deliver_review(s,packet,
            {'id':'owner-report','channel':'owner','outcome_key':'result','framework_revision':1},self.project))
        state=self.workspace.snapshot('lamp');self.assertEqual(len(state['decisions']),before)

    def test_fresh_request_update_can_bind_an_action_to_an_existing_card(self):
        from fab_sync.web.framework import deliver_review
        q=next(q for q in self.workspace.snapshot('lamp')['decisions'] if q['id']==self.request_id)
        packet=report(request_updates=[{'authority_area':'personal_preference','id':q['id'],'expected_revision':2,'expected_response_at':q.get('answered_at',''),
            'action':'refresh','reason':'Review a structured grant rather than confirming prose.',
            'headline':'Review and apply this grant','summary':'Review the explicit allowance and limits.',
            'detail':'Retain consumed effort and owner identity.','when':'When ready to apply the approved digital allowance.',
            'timing':'now','options':[],'references':self.refs,'proposed_action':self.operation()}])
        self.workspace.mutate('lamp',lambda s:deliver_review(s,packet,
            {'id':'assigner-refresh','channel':'orchestrator','framework_revision':1},self.project))
        q=next(q for q in self.workspace.snapshot('lamp')['decisions'] if q['id']==self.request_id)
        self.assertEqual(q['request_revision'],3);self.assertEqual(q['administrative_action']['request_revision'],3)
        self.assertEqual(actions.canonical(q['instruction_history'][-1]['proposed_action']),self.operation())
