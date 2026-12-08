"""Readiness changes lead to work or owned waits, rather than generic reauthorization."""
from copy import deepcopy

import test_v3_stage1 as stage1
from framework_fixture import aligned_fixture
from fab_sync.web.workspace import Workspace
from fab_sync.web import communications
from fab_sync.web.v3_protocol import normalize, schema, instructions, INSTRUCTIONS
from fab_sync.web.requirement_amendments import token


class DeferralContractTests(stage1.WebFixture):
    owner = stage1.Stage1Tests.owner
    runtime = stage1.Stage1Tests.runtime
    settled = stage1.Stage1Tests.settled

    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}');self.workspace=Workspace(self.repo)
        def baseline(s):
            aligned_fixture(s);s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',baseline)
        self.output=self.project/'artifacts/outcomes/design/proposal.txt'
        self.output.parent.mkdir(parents=True);self.output.write_text('Saved digital proposal; no physical verification.')

    def deferred(self, **changes):
        return {'state':'deferred','reason':'The completed setup does not grant broader execution authority.',
            'wake_on':'A separate instruction authorizing project progression.','wait_for':[],
            'references':[stage1.reference()],'goal_ids':['g1'],**changes}

    def test_generic_permission_deferral_is_rejected_even_with_saved_evidence(self):
        state=self.workspace.snapshot('lamp');before=deepcopy(state)
        for value in (self.deferred(),self.deferred(economic_stop=None)):
            with self.assertRaisesRegex(ValueError,'generic permission'):
                communications.validate_disposition(state,value,{'assignments':[]})
        self.assertEqual(state,before)

    def test_economic_stop_requires_explicit_judgment_and_saved_evidence(self):
        state=self.workspace.snapshot('lamp')
        value=self.deferred(reason='Another unchanged fixture attempt has no expected value.',
            wake_on='Changed evidence or a different viable approach.',economic_stop=stage1.economic_stop())
        communications.validate_disposition(state,value,{'assignments':[]})
        with self.assertRaisesRegex(ValueError,'Deferring the project passively is a no go'):
            communications.validate_disposition(state,value,{'assignments':[]},enforce_work_rules=True)
        for changes in ({'economic_stop':{}},{'economic_stop':{**stage1.economic_stop(),'why_not_worthwhile':''}},
                        {'references':[]},{'references':[{'kind':'web','target':'https://example.com','label':'Only a web link'}]},
                        {'state':'waiting'}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                communications.validate_disposition(state,{**value,**changes},{'assignments':[]})

    def test_actual_client_hold_is_preserved_without_inventing_an_economic_reason(self):
        for action in ('pause','stop'):
            state=self.workspace.snapshot('lamp');state['project_control']={'last_action':action}
            communications.validate_disposition(state,self.deferred(reason='Honor the actual client hold.'),{},
                                               enforce_work_rules=True)

    def test_waits_require_live_exact_dependencies_and_preserve_specific_authority_gate(self):
        self.owner();state=self.workspace.snapshot('lamp')
        state['decisions'].append({'id':'hardware-permission','status':'pending',
            'request_kind':'decision','authority_area':'external_commitment'})
        for kind,identity in [('human_response','hardware-permission'),('owner_return','active-owner'),('external_return','operator')]:
            state['jobs'].append({'id':'active-owner','outcome_key':'design','status':'running'})
            state['external_owner_jobs']={'operator':{'task_id':'operator','status':'received'}}
            value=self.deferred(state='waiting',reason='Only the named hardware validation needs this input.',
                wake_on='The exact outstanding input arrives.',wait_for=[{'kind':kind,'id':identity}])
            communications.validate_disposition(state,value,{})
            communications.validate_disposition(state,{**value,'state':'deferred'},{},enforce_work_rules=True)
        state['decisions'][-1]['status']='answered'
        with self.assertRaisesRegex(ValueError,'outstanding'):
            communications.validate_disposition(state,self.deferred(wait_for=[{'kind':'human_response','id':'hardware-permission'}]),{})

    def test_existing_unbound_deferral_is_visible_as_needing_correction_without_rewriting_it(self):
        state=self.workspace.snapshot('lamp');state['jobs']=[{'id':'old','status':'complete'}]
        state['coordination_disposition']={**self.deferred(),'job_id':'old','framework_revision':state['framework']['revision'],
            'requirement_tokens':{r['id']:token(r) for r in state['requirements']}}
        before=deepcopy(state);status=communications.status(state)
        self.assertEqual(status['state'],'coordination_needed')
        self.assertIn('generic permission',status['detail'])
        self.assertEqual(state,before)

    def test_typed_contract_and_instructions_distinguish_economics_from_authority(self):
        choices=schema('orchestrator')['properties']['actions']['items']['anyOf']
        contract=next(c['properties']['value'] for c in choices if c['properties']['kind']['enum']==['dispose_project'])
        self.assertIn('economic_stop',contract['required'])
        data=self.deferred(economic_stop=stage1.economic_stop())
        normalized=normalize(stage1.report(stage1.action('dispose_project',**data)),{'channel':'orchestrator'})
        self.assertEqual(normalized['coordination_disposition']['economic_stop'],data['economic_stop'])
        self.assertIn('does not revoke standing delegation',INSTRUCTIONS)
        for job in ({'channel':'orchestrator'},{'channel':'owner','outcome_key':'design'}):
            prompt=instructions(job)
            self.assertIn('Human-added rules of work (verbatim)',prompt)
            self.assertIn('Deferring the project passively is a no go.',prompt)
            self.assertIn('materially different designs to the same problem, not just different engineering solutions to one design',prompt)

    def test_readiness_intake_corrects_invalid_deferral_in_same_task_and_starts_authorized_owner(self):
        self.owner();original_constraints=self.workspace.snapshot('lamp')['outcomes']['design']['constraints'];calls=[]
        def provider(state,job,emit,stop):
            calls.append((job['id'],job.get('outcome_key')))
            if job.get('outcome_key'):
                return stage1.report(stage1.update())
            if len(calls)==1:
                return stage1.report(stage1.action('dispose_project',**self.deferred(economic_stop=stage1.economic_stop())))
            if state['outcomes']['design'].get('goal_attainment')=='achieved':
                return stage1.report(stage1.disposition())
            return stage1.report(stage1.assign('design'))
        runtime=self.runtime(provider)
        receipt=runtime.intake_message('lamp',{'submission_id':'readiness-result',
            'message':'Runtime prerequisite resolved. Assess saved work and lead already-authorized digital progression; no hardware authority granted.'})
        state=self.wait_for(lambda s:self.settled(s) and any(j.get('outcome_key') for j in s['jobs']),seconds=8)
        owner=next(j for j in state['jobs'] if j.get('outcome_key'))
        coordinator=next(j for j in state['jobs'] if j['id']==receipt['task_id'])
        self.assertEqual(coordinator['status'],'complete',coordinator.get('error'))
        self.assertEqual(owner['status'],'complete',owner.get('error'))
        self.assertTrue(owner.get('started_at'))
        self.assertEqual(calls[:2],[(receipt['task_id'],None),(receipt['task_id'],None)])
        self.assertEqual(sum(key=='design' for _,key in calls),1)
        self.assertEqual(state['decisions'],[])
        self.assertFalse(any(j.get('trigger')=='communication_repair' for j in state['jobs']))
        self.assertEqual(state['outcomes']['design']['constraints'],original_constraints)

    def test_proposal_for_client_decision_creates_an_owned_wait(self):
        def provider(*_):
            return stage1.report(stage1.request_scope_decision(), stage1.action('dispose_project', **self.deferred(
                state='waiting', reason='The existing digital result is complete and the next useful work requires the new prototype scope.',
                wake_on='The client chooses whether to add the prototype.',
                wait_for=[{'kind':'human_response','id':'submitted'}], economic_stop=None)),
                status='needs_input')
        runtime=self.runtime(provider)
        runtime.intake_message('lamp',{'submission_id':'build-scope','message':'Bring me a proposal for the first build.'})
        state=self.wait_for(lambda s:self.settled(s) and bool(s['decisions']))
        request=state['decisions'][0]
        self.assertEqual(state['coordination_disposition']['state'],'waiting')
        self.assertEqual(state['coordination_disposition']['wait_for'],[{'kind':'human_response','id':request['id']}])
        self.assertEqual(state['project_status']['label'],'Waiting for your decision')

    def test_scoped_observation_saves_without_promoting_it_to_a_project_wait(self):
        self.owner()
        scope=[{'outcome_key':'design','activity':'site-fit'}]
        def provider(*_):
            return stage1.report(stage1.action('ask_client',request_kind='observation',area=None,
                why_client='Only the client can identify the existing backdrop at this site.',
                headline='Is a plain backdrop already available?',question='A rough size or none known is enough.',
                options=[],references=[stage1.reference()],scope_target=None,applies_to=scope),
                status='needs_input')
        runtime=self.runtime(provider)
        receipt=runtime.intake_message('lamp',{'submission_id':'site-input','message':'Reconcile the site backdrop.'})
        state=self.wait_for(lambda s:self.settled(s) and bool(s['decisions']))
        request=state['decisions'][0]
        self.assertEqual(request['status'],'pending')
        self.assertEqual(request['origin_job_id'],receipt['task_id'])
        self.assertEqual(request['applies_to'],scope)
        self.assertEqual(request['request_view']['affected_work'],['Useful design / site-fit'])
        self.assertFalse(state.get('coordination_disposition'))
        self.assertEqual(state['project_status']['pending_decisions'],1)
        self.assertNotIn(state['project_status']['label'],('Waiting for your input','Waiting for your decision'))
        self.assertEqual([j['id'] for j in state['jobs']],[receipt['task_id']])

        with self.assertRaisesRegex(ValueError,'activity|scoped'):
            communications.validate_disposition(state,self.deferred(state='waiting',
                reason='Waiting on the room backdrop.',wake_on='The site observation arrives.',
                wait_for=[{'kind':'human_response','id':request['id']}]),{},enforce_work_rules=True)

    def test_plan_linked_activity_question_is_local_without_direct_request_metadata(self):
        state=self.workspace.snapshot('lamp')
        request={'id':'site-input','status':'pending','coordination_key':'site-check'}
        state['decisions']=[request]
        state['coordination_plan']={'prerequisites':[{'key':'site-check','decision_id':request['id'],
            'applies_to':[{'outcome_key':'design','activity':'site-fit'}]}], 'workstreams':[]}
        self.assertFalse(communications.pending_project_input(state,request))
        with self.assertRaisesRegex(ValueError,'activity|scoped'):
            communications.validate_disposition(state,self.deferred(state='waiting',
                reason='Waiting on the room backdrop.',wake_on='The site observation arrives.',
                wait_for=[{'kind':'human_response','id':request['id']}]),{},enforce_work_rules=True)

        state['coordination_plan']['workstreams']=[{'prerequisite_keys':['site-check']}]
        self.assertTrue(communications.pending_project_input(state,request))
