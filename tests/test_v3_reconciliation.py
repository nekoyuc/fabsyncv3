"""Contract boundaries from first-project incidents, exercised in fresh stores."""
from copy import deepcopy
import json
import re

from test_web import WebFixture
from framework_fixture import aligned_fixture
import test_v3_stage1 as stage1
from fab_sync.web import coordination,ownership,outcomes
from fab_sync.web.v3_protocol import normalize,schema


class ReconciliationTests(WebFixture):
    def setUp(self):
        super().setUp()
        def seed(s):aligned_fixture(s);s['requirements'][0]['status']='accepted'
        self.workspace.mutate('lamp',seed)
        self.owner()
        self.output=self.project/'artifacts/outcomes/design/proposal.txt'
        self.output.parent.mkdir(parents=True,exist_ok=True);self.output.write_text('Saved provisional digital evidence; no physical tests.')

    owner=stage1.Stage1Tests.owner
    runtime=stage1.Stage1Tests.runtime
    settled=stage1.Stage1Tests.settled

    def coordination_plan(self,s,prerequisites=(),status='ready',reason='Preserve the same owner and goal.'):
        o=s['outcomes']['design']
        return {'expected_revision':s.get('coordination_plan',{}).get('revision',0),'summary':'Independent preparation with a later integration gate.',
            'prerequisites':list(prerequisites),'workstreams':[{'key':o['key'],'title':o['title'],'reason':reason,
                'next_step':'Finish the next useful activity when its actual inputs exist.','status':status,'prerequisite_keys':[],
                'expected_scope_revision':o['scope_revision'],**{k:deepcopy(o[k]) for k in
                    ('owner','success_criteria','goal_ids','requirement_ids','tags','work_kind','constraints','interfaces')}}]}

    def gate(self,**changes):
        return {'key':'actual-sample','title':'Actual sample measurement','owner':'Client','owner_type':'human',
            'action':'Provide the missing measurement only if unavailable in existing records.','completion':'A recorded actual measurement.',
            'when':'Before real integration; digital investigation proceeds independently.','timing':'next_access','status':'open',
            'request_kind':'observation','authority_area':None,'references':[],
            'applies_to':[{'outcome_key':'design','activity':'integrate'}]}|changes

    def test_prerequisite_capacity_counts_only_open_entries_and_keeps_resolved_references(self):
        resolved=[self.gate(key=f'resolved-{i}',status='resolved',references=[stage1.reference()]) for i in range(20)]
        opened=[self.gate(key=f'open-{i}') for i in range(16)]
        def prepare(s):
            p=self.coordination_plan(s,resolved+opened,status='blocked')
            p['workstreams'][0]['prerequisite_keys']=[r['key'] for r in p['prerequisites']]
            coordination.apply_plan(s,p,{'id':'initial','channel':'orchestrator'})
        self.workspace.mutate('lamp',prepare)
        before=self.workspace.snapshot('lamp');saved=before['coordination_plan']
        persisted=self.workspace.mutate('lamp',deepcopy)
        self.assertEqual(len(saved['prerequisites']),36)
        self.assertEqual(len(saved['workstreams'][0]['prerequisite_keys']),36)
        self.assertEqual(sum(p['status']=='open' for p in saved['prerequisites']),16)
        excessive=self.coordination_plan(before,saved['prerequisites']+[self.gate(key='seventeenth')])
        with self.assertRaisesRegex(ValueError,'17 open prerequisites; maximum is 16'):
            self.workspace.mutate('lamp',lambda s:coordination.apply_plan(s,excessive,{'id':'too-many','channel':'orchestrator'}))
        self.assertEqual(self.workspace.mutate('lamp',deepcopy),persisted)

    def test_partial_updates_enforce_merged_open_capacity_including_reopening(self):
        rows=[self.gate(key=f'history-{i}',status='resolved',references=[stage1.reference()]) for i in range(14)]
        rows += [self.gate(key=f'input-{i}') for i in range(2)]
        self.workspace.mutate('lamp',lambda s:coordination.apply_plan(s,self.coordination_plan(s,rows),{'id':'initial','channel':'orchestrator'}))
        original=deepcopy(self.workspace.snapshot('lamp')['coordination_plan']['prerequisites'])
        def patch(entries):
            def apply(s):
                value={'expected_revision':s['coordination_plan']['revision'],'summary':'Update only the affected prerequisites.',
                       'prerequisites':entries,'workstreams':[]}
                coordination.apply_plan(s,coordination.expand_patch(s,value),{'id':'patch','channel':'orchestrator'})
            return self.workspace.mutate('lamp',apply)
        patch([self.gate(key='input-2')])
        s=self.workspace.snapshot('lamp')
        self.assertEqual(len(s['coordination_plan']['prerequisites']),17)
        self.assertEqual(sum(p['status']=='open' for p in s['coordination_plan']['prerequisites']),3)
        self.assertEqual(s['coordination_plan']['prerequisites'][:16],original)
        patch([self.gate(key=f'input-{i}') for i in range(3,16)])
        before=self.workspace.mutate('lamp',deepcopy)
        with self.assertRaisesRegex(ValueError,'17 open prerequisites'):
            patch([self.gate(key='input-16')])
        self.assertEqual(self.workspace.mutate('lamp',deepcopy),before)
        with self.assertRaisesRegex(ValueError,'17 open prerequisites'):
            patch([self.gate(key='history-0')])
        self.assertEqual(self.workspace.mutate('lamp',deepcopy),before)
        patch([self.gate(key='input-0',status='resolved',references=[stage1.reference()]),self.gate(key='history-0')])
        s=self.workspace.snapshot('lamp')
        self.assertEqual(sum(p['status']=='open' for p in s['coordination_plan']['prerequisites']),16)
        self.assertEqual(len(s['coordination_plan']['prerequisites']),30)
        # Capacity changes leave resolution evidence and scope/version checks intact.
        before=self.workspace.mutate('lamp',deepcopy)
        with self.assertRaisesRegex(ValueError,'reference'):
            patch([self.gate(key='input-1',status='resolved')])
        self.assertEqual(self.workspace.mutate('lamp',deepcopy),before)
        with self.assertRaisesRegex(ValueError,'plan changed'):
            coordination.expand_patch(s,{'expected_revision':0,'summary':'Stale','prerequisites':[],'workstreams':[]})

    def test_plan_schemas_allow_resolved_history_beyond_open_limit(self):
        from fab_sync.web.agents import COORDINATION_SCHEMA
        from fab_sync.web.v3_protocol import instructions
        self.assertNotIn('maxItems',COORDINATION_SCHEMA['properties']['prerequisites'])
        self.assertNotIn('maxItems',COORDINATION_SCHEMA['properties']['workstreams']['items']['properties']['prerequisite_keys'])
        for a in schema('orchestrator')['properties']['actions']['items']['anyOf']:
            if a['properties']['kind']['enum'][0] in {'plan','patch_plan'}:
                p=a['properties']['value']['properties']
                self.assertNotIn('maxItems',p['prerequisites'])
                self.assertIn('16 open prerequisites',p['prerequisites']['description'])
                self.assertNotIn('maxItems',p['workstreams']['items']['properties']['prerequisite_keys'])
        self.assertIn('at most 16 open prerequisites',instructions({'channel':'orchestrator'}))

    def test_future_observation_gates_only_its_activity_without_new_owner(self):
        def prepare(s):
            coordination.apply_plan(s,self.coordination_plan(s,[self.gate()]),{'id':'root','channel':'orchestrator'})
            ownership.workflow(s,s['outcomes']['design'],{'expected_revision':0,'independent_work':'Prepare while awaiting the sample.',
                'activities':[{'key':k,'title':k,'status':'ready','depends_on':[],'waiting_for':'','references':[]} for k in ('prepare','integrate')]},
                {'id':'owner','outcome_key':'design'},self.project)
        self.workspace.mutate('lamp',prepare)
        s=self.workspace.snapshot('lamp');o=s['outcomes']['design'];outcomes.can_run(s,o)
        self.assertEqual([a['key'] for a in ownership.runnable(o,s)],['prepare'])
        self.assertEqual(set(s['outcomes']),{'design'})
        q=s['decisions'][-1];self.assertEqual(q['request_kind'],'observation');self.assertIsNone(q.get('authority_area'))
        self.assertEqual(q['human_action']['affected_work'],[o['title']+' / integrate'])
        packet=normalize(stage1.report(stage1.update()),{'channel':'owner'})
        from fab_sync.web.scope import binding
        from fab_sync.web.requirement_amendments import bindings
        owner_job={'id':'owner','outcome_key':'design','outcome_scope_revision':o['scope_revision'],
            'framework_revision':s['framework']['revision'],'scope_binding':binding(s,o),'requirement_tokens':bindings(s,o)}
        with self.assertRaisesRegex(ValueError,'activity prerequisites'):
            outcomes.report(s,packet,owner_job,self.project)
        def resolve(s):
            p=deepcopy(s['coordination_plan']['prerequisites'][0]);p.update(status='resolved',references=[stage1.reference()])
            coordination.apply_plan(s,self.coordination_plan(s,[p]),{'id':'resolve','channel':'orchestrator'})
        self.workspace.mutate('lamp',resolve);s=self.workspace.snapshot('lamp')
        self.assertEqual([a['key'] for a in ownership.runnable(s['outcomes']['design'],s)],['prepare','integrate'])

    def test_decision_and_observation_do_not_share_approval_authority(self):
        from fab_sync.web.requests import create
        s=self.workspace.snapshot('lamp');before=deepcopy(s['authority'])
        q=create(s,{'headline':'Missing measured input','summary':'What was measured?','detail':'Only this person has the measurement.',
            'request_kind':'observation','authority_area':None},'orchestrator')
        self.assertEqual(s['authority'],before);self.assertEqual(q['request_kind'],'observation')
        with self.assertRaisesRegex(ValueError,'cannot grant'):
            create(s,{'request_kind':'observation','authority_area':'external_commitment'},'orchestrator')
        with self.assertRaisesRegex(ValueError,'client-owned'):
            create(s,{'request_kind':'decision','authority_area':None},'orchestrator')
        with self.assertRaisesRegex(ValueError,'approval or executable'):
            create(s,{'request_kind':'observation','authority_area':None,'proposed_action':{'kind':'effort_grant'}},'orchestrator')

    def test_context_bundle_is_atomic_and_budget_failure_leaves_no_partial_snapshot(self):
        from fab_sync.web.context import build_v3_context,ContextLimitError,source_file
        s=self.workspace.snapshot('lamp');job={'id':'fresh-context','channel':'orchestrator','prompt':'Inspect the current brief.'}
        result=build_v3_context(s,job,models=[],local_skills=[],knowledge_root=str(self.repo/'knowledge'))
        body=json.loads(result.text);context=source_file(self.project,result.manifest_path)
        records=source_file(self.project,body['record_history_source'])
        self.assertEqual(context.parent,records.parent)
        before=set((self.project/'artifacts/webui/.context').iterdir())
        s['framework']['content']['scope']='A large current scope. '*2000
        with self.assertRaises(ContextLimitError):
            build_v3_context(s,job,models=[],local_skills=[],knowledge_root=str(self.repo/'knowledge'),max_chars=16000)
        self.assertEqual(set((self.project/'artifacts/webui/.context').iterdir()),before)

    def test_pending_peer_checkpoint_is_owned_work_not_an_idle_repair(self):
        from fab_sync.web.communications import finish
        s=self.workspace.snapshot('lamp')
        current={'id':'current-review','channel':'orchestrator','status':'running','trigger':'completion_checkpoint'}
        peer={'id':'peer-review','channel':'orchestrator','status':'held','review_for':'peer-owner'}
        s['jobs'].extend([current,peer])
        result=normalize(stage1.report(),{'channel':'orchestrator'})
        finish(s,result,current)
        self.assertFalse(any(d.get('trigger')=='communication_repair' for d in s.get('outcome_outbox',[])))
        peer['status']='complete';finish(s,result,current)
        self.assertEqual(sum(d.get('trigger')=='communication_repair' for d in s.get('outcome_outbox',[])),1)

    def test_native_knowledge_citation_is_checked_as_a_versioned_record(self):
        from fab_sync.web.knowledge import KnowledgeLibrary
        library=KnowledgeLibrary(self.repo)
        receipt=library.apply('knowledge_update',{'kind':'observation','title':'A bounded software observation',
            'content':'A synthetic checked finding, not physical proof.','subjects':['software execution']},
            {'actor':'Human'},'citation-fixture')
        calls=[]
        def provider(s,j,*args):
            calls.append(j['id'])
            ref={'kind':'knowledge','target':('K-0000000000000000' if len(calls)==1 else receipt['id'])+'@1','label':'Exact native knowledge version'}
            disposition=stage1.disposition();disposition['value']['references'].append(ref)
            return stage1.report(disposition)
        runtime=self.runtime(provider);runtime.submit('lamp','orchestrator','Use a valid exact Knowledge citation.')
        s=self.wait_for(lambda s:s['jobs'] and self.settled(s))
        self.assertEqual(calls,[calls[0],calls[0]]);self.assertEqual(s['jobs'][0]['status'],'complete')

    def test_native_schema_and_runtime_agree_on_dependency_activity_keys(self):
        alternatives=schema('orchestrator')['properties']['actions']['items']['anyOf']
        contract=next(a['properties']['value'] for a in alternatives if a['properties']['kind']['enum']==['review_delegation'])
        pattern=contract['properties']['dependencies']['items']['properties']['activity']['pattern']
        self.assertTrue(re.fullmatch(pattern,''));self.assertTrue(re.fullmatch(pattern,'real-integration'))
        self.assertFalse(re.fullmatch(pattern,'A sentence describing integration'))
        for role in ('owner','orchestrator'):
            for a in schema(role)['properties']['actions']['items']['anyOf']:
                if a['properties']['kind']['enum']==['continue']:
                    self.assertNotIn('pattern',a['properties']['value']['properties']['prompt'])
        bad=stage1.action('review_delegation',dependencies=[{'activity':'A sentence describing integration'}])
        with self.assertRaisesRegex(ValueError,r'review_delegation.dependencies\[0\].activity'):
            normalize(stage1.report(bad),{'channel':'orchestrator'})

    def test_explicit_checkpoint_reason_is_not_overwritten_by_plan_reason(self):
        calls=[]
        self.workspace.mutate('lamp',lambda s:coordination.apply_plan(s,self.coordination_plan(s),{'id':'initial-plan','channel':'orchestrator'}))
        def provider(s,j,*args):
            calls.append(j['id'])
            if j.get('outcome_key'):return stage1.report(stage1.update(attained='progress'))
            original=next(t for t in s['jobs'] if t['id']==j['review_for'])
            gate=stage1.disposition('waiting')
            gate['value'].update(reason='The checkpoint settled digital work and the only useful next stage needs a scope decision.',
                wake_on='The client decides on the proposed prototype scope.',
                wait_for=[{'kind':'human_response','id':'submitted'}])
            return stage1.report(stage1.action('patch_plan',**self.coordination_plan(s,status='deferred',reason='Wait for useful new evidence.')),
                stage1.action('review_handoff',task_id=original['id'],expected_framework_revision=s['framework']['revision'],
                    expected_scope_revision=s['outcomes']['design']['scope_revision'],disposition='record_next_action',
                    reason='Reviewed the exact evidence; the digital checkpoint is progress, not physical goal achievement.',references=[stage1.reference()]),
                stage1.request_scope_decision(),gate)
        runtime=self.runtime(provider)
        runtime.submit('lamp','owner','Produce the saved digital checkpoint.',outcome_key='design',effort_limit_seconds=120,
            on_completion={'action':'orchestrator_review','reason':'Choose useful next work.','boundary':'shared_boundary'})
        s=self.wait_for(lambda s:len(s['jobs'])>=2 and self.settled(s),seconds=8)
        self.assertEqual(len(calls),2);self.assertTrue(all(j['status']=='complete' for j in s['jobs']))
        handoff=s['jobs'][0]['completion_handoff']
        self.assertEqual(handoff['status'],'reviewed');self.assertIn('Reviewed the exact evidence',handoff['reason'])
        self.assertEqual(s['outcomes']['design']['status'],'deferred')
        self.assertEqual(s['coordination_disposition']['wait_for'],[{'kind':'human_response','id':s['decisions'][0]['id']}])

    def test_assignment_scope_failure_is_corrected_before_commit(self):
        root_calls=[]
        def provider(s,j,*args):
            if j.get('outcome_key'):return stage1.report(stage1.update())
            if j['trigger']!='chat':return stage1.report(stage1.disposition())
            root_calls.append(j['id'])
            assignment=stage1.assign('design',revision=999 if len(root_calls)==1 else 1)
            return stage1.report(assignment)
        runtime=self.runtime(provider);runtime.submit('lamp','orchestrator','Assign the same accepted result.')
        s=self.wait_for(lambda s:len(s['jobs'])>=2 and self.settled(s),seconds=8)
        self.assertEqual(root_calls,[root_calls[0],root_calls[0]])
        self.assertFalse(any(j['trigger']=='coordination_recovery' for j in s['jobs']))
        self.assertTrue(all(j['status']=='complete' for j in s['jobs']))
        self.assertFalse(s['decisions'])

    def test_rejected_shape_does_not_claim_independent_actions_already_committed(self):
        calls=[]
        def provider(s,j,*args):
            calls.append(j)
            req=stage1.action('propose_requirement',text='An additional meaningful product outcome.',verification='Inspect the saved result.',
                readiness='draft',review_reason='Needs client review.',open_questions='',references=[])
            if len(calls)==1:return stage1.report(req,stage1.action('review_delegation',dependencies=[{'activity':'Human readable activity sentence'}]))
            self.assertNotIn('Already committed actions have receipts; preserve them.',j['prompt'])
            return stage1.report(req,stage1.disposition())
        runtime=self.runtime(provider);runtime.submit('lamp','orchestrator','Retain a useful proposed requirement.')
        s=self.wait_for(lambda s:s['jobs'] and self.settled(s))
        self.assertEqual(len(calls),2)
        self.assertEqual(sum(r['text']=='An additional meaningful product outcome.' for r in s['requirements']),1)
        self.assertEqual(len(s.get('action_receipts',{})),1)
