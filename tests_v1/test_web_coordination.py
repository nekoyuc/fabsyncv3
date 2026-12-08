from copy import deepcopy
import json
import threading

from coordination_fixture import plan
from fab_sync.web.coordination import apply_plan, ready_unassigned, validate
from fab_sync.web.agents import result_schema
from fab_sync.web.context import build_context
from test_web import WebFixture, response


class CoordinationTests(WebFixture):
    def apply(self,p=None):
        return self.workspace.mutate('lamp',lambda s:apply_plan(s,p or plan(),{'id':'coord','channel':'orchestrator'}))

    def test_human_assignment_is_actionable_durable_and_shared_with_decision_inbox(self):
        self.apply();s=self.workspace.snapshot('lamp')
        d=s['decisions'][0]
        self.assertEqual(d['status'],'pending')
        self.assertEqual(d['human_action']['owner'],'Camera recipient — human team')
        self.assertEqual(d['human_action']['affected_work'],['Actual camera imaging baseline'])
        self.assertIn('cable',d['human_action']['completion'])
        self.assertIn('shipment',d['human_action']['when'])
        self.assertEqual(s['coordination_plan']['prerequisites'][0]['decision_id'],d['id'])
        self.assertEqual(s['project_status']['state'],'coordination_needed')
        self.assertIn('Booth material',s['project_status']['detail'])
        self.apply(plan(1));self.assertEqual(len(self.workspace.snapshot('lamp')['decisions']),1)

    def test_answered_action_is_not_reopened_and_resolution_requires_evidence(self):
        self.apply()
        self.workspace.mutate('lamp',lambda s:s['decisions'][0].update(status='answered',answer='Camera arrived; USB cable shown.',answered_at='2026-10-17T10:00:00Z'))
        self.apply(plan(1));s=self.workspace.snapshot('lamp')
        self.assertEqual(len(s['decisions']),1);self.assertEqual(s['decisions'][0]['status'],'answered')
        p=plan(2);p['prerequisites'][0]['status']='resolved'
        with self.assertRaisesRegex(ValueError,'reference'):self.apply(p)
        p['prerequisites'][0]['references']=[{'kind':'decision','target':s['decisions'][0]['id'],'label':'Arrival evidence'}]
        p['workstreams'][0].update(status='ready',reason='Human supplied the camera and connection evidence.')
        self.apply(p)
        self.assertEqual(self.workspace.snapshot('lamp')['coordination_plan']['prerequisites'][0]['status'],'resolved')

    def test_invalid_dependencies_stale_edits_and_silent_omission_are_atomic(self):
        self.apply();before=self.workspace.snapshot('lamp')
        for kind in ['ready-with-open-input','blocked-without-input','missing-owner','omit-open','stale']:
            p=plan(1)
            if kind=='ready-with-open-input':p['workstreams'][0]['status']='ready'
            if kind=='blocked-without-input':p['workstreams'][0]['prerequisite_keys']=[]
            if kind=='missing-owner':p['prerequisites'][0]['owner']=''
            if kind=='omit-open':p['prerequisites']=[];p['workstreams']=p['workstreams'][1:]
            if kind=='stale':p['expected_revision']=0
            with self.subTest(kind=kind),self.assertRaises(ValueError):self.apply(p)
            self.assertEqual(before,self.workspace.snapshot('lamp'))

    def test_partial_blocker_does_not_hide_active_or_ready_work_and_pause_remains_explicit(self):
        self.apply()
        s=self.workspace.snapshot('lamp')
        self.assertEqual([w['key'] for w in ready_unassigned(s)],['materials'])
        self.assertEqual(ready_unassigned(s,[{'channel':'owner'}]),[])
        self.workspace.mutate('lamp',lambda s:s['jobs'].append({'id':'work','channel':'owner','status':'running','prompt':'Compare materials'}))
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'],'running')
        self.workspace.mutate('lamp',lambda s:(s['jobs'][0].update(status='held'),s.update(project_control={'last_action':'pause','paused_at':'2026-10-17T00:00:00Z'})))
        self.assertEqual(self.workspace.snapshot('lamp')['project_status']['state'],'paused')

    def test_a_task_in_one_component_does_not_cover_every_workstream_in_that_component(self):
        p=plan();p['workstreams'][2].update(channel='designing',status='ready')
        self.apply(p);s=self.workspace.snapshot('lamp')
        self.assertEqual([w['key'] for w in ready_unassigned(s,[{'channel':'owner','workstream_keys':['materials']}])],['supports'])
        s['jobs'].append({'id':'specific','channel':'owner','status':'running','workstream_keys':['materials']})
        self.assertEqual([w['key'] for w in ready_unassigned(s)],['supports'])
        s['jobs'][0].update(status='held',framework_deferred=True)
        self.assertEqual([w['key'] for w in ready_unassigned(s)],['materials','supports'])

    def test_waiting_names_the_prerequisite_and_its_owner_instead_of_generic_blocked(self):
        p=plan();p['workstreams'][1]['status']='deferred';self.apply(p)
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['project_status']['state'],'waiting')
        self.assertIn('Camera recipient',s['project_status']['detail'])
        self.assertIn('Report camera arrival',s['project_status']['detail'])
        self.assertIn('separately deferred',s['project_status']['detail'])

    def test_manager_cannot_publish_a_project_dependency_plan(self):
        runtime=self.runtime(lambda *args:response())
        with self.assertRaisesRegex(ValueError,'Only the orchestrator'):
            runtime._validate(response(coordination_plans=[plan()]),{'channel':'owner'})
        self.assertEqual(result_schema('research')['properties']['coordination_plans']['maxItems'],0)
        self.assertEqual(result_schema('orchestrator')['properties']['coordination_plans']['minItems'],1)

    def test_ready_unassigned_work_gets_one_bounded_coordination_repair_not_an_endless_loop(self):
        calls=[]
        def provider(s,j,*args):
            calls.append(j['trigger'])
            return response(decisions=[],status='blocked',coordination_plans=[plan(s.get('coordination_plan',{}).get('revision',0))])
        runtime=self.runtime(provider);runtime.start_project('lamp')
        s=self.wait_for(lambda s:len(s['jobs'])==2 and all(j['status']=='complete' for j in s['jobs']))
        self.assertEqual(calls,['project_start','dependency_review'])
        self.assertEqual(s['project_status']['state'],'coordination_needed')
        self.assertEqual(len(s['decisions']),1)

    def test_partial_camera_dependency_allows_independent_manager_dispatch(self):
        entered=threading.Event();release=threading.Event();self.addCleanup(release.set)
        def provider(s,j,*args):
            if j['trigger']=='project_start':
                return response(decisions=[],status='active',coordination_plans=[plan()],assignments=[{
                    'task':'Compare booth materials without needing camera optics to be finalized.',
                    'model':'fixture','model_reason':'Bounded conceptual comparison'}])
            if j['channel']=='owner':entered.set();release.wait(3)
            return response(decisions=[],status='complete')
        runtime=self.runtime(provider);runtime.start_project('lamp');self.assertTrue(entered.wait(2))
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['project_status']['state'],'running')
        self.assertEqual(s['coordination_plan']['workstreams'][0]['status'],'blocked')
        self.assertEqual(s['decisions'][0]['status'],'pending')

    def test_current_dependency_plan_has_a_required_context_source_under_a_tight_budget(self):
        self.apply();s=self.workspace.snapshot('lamp')
        s['coordination_plan']['summary']='Evidence '*3000
        built=build_context(s,{'id':'ctx','channel':'orchestrator','role':'orchestrator','prompt':'Coordinate work'},
            writable_roots=[str(self.project)],local_skills=[],models=[],max_chars=16000)
        c=json.loads(built.text)
        self.assertTrue(any(r['source']=='coordination_plan' for r in c['required_reads']))
        saved=json.loads((self.project/c['context_sources']['coordination_plan']['path']).read_text())
        self.assertEqual(saved,s['coordination_plan'])

    def test_growing_plan_keeps_completed_work_beyond_old_cap_and_at_new_boundary(self):
        p=plan()
        for count in [25,100]:
            p['expected_revision']=self.workspace.snapshot('lamp').get('coordination_plan',{}).get('revision',0)
            while len(p['workstreams'])<count:
                p['workstreams'].append({'key':f'completed-{len(p["workstreams"])}','title':'Retained completed outcome',
                    'status':'complete','prerequisite_keys':[],
                    'reason':'Evidence is saved; retain the completed work as context.','next_step':'No repeat work.'})
            self.apply(p)
            saved=self.workspace.snapshot('lamp')
            self.assertEqual(len(saved['coordination_plan']['workstreams']),count)
            self.assertEqual([w['key'] for w in saved['coordination_plan']['workstreams']],[w['key'] for w in p['workstreams']])
            self.assertEqual(len(saved['decisions']),1)
        before=self.workspace.snapshot('lamp')
        p['expected_revision']=before['coordination_plan']['revision']
        p['workstreams'].append({**p['workstreams'][-1],'key':'one-too-many'})
        with self.assertRaisesRegex(ValueError,'contains 101 workstreams; expected 1–100'):self.apply(p)
        self.assertEqual(self.workspace.snapshot('lamp'),before)
        p=plan(before['coordination_plan']['revision'])
        p['prerequisites']=[{**deepcopy(p['prerequisites'][0]),'key':f'input-{i}'} for i in range(17)]
        with self.assertRaisesRegex(ValueError,'contains 17 open prerequisites; maximum is 16'):self.apply(p)
        self.assertEqual(self.workspace.snapshot('lamp'),before)
        schema=result_schema('orchestrator')['properties']
        self.assertEqual(schema['coordination_plans']['items']['properties']['workstreams']['maxItems'],100)
        self.assertNotIn('maxItems',schema['coordination_plans']['items']['properties']['prerequisites'])
        self.assertEqual(schema['assignments']['items']['properties']['workstream_keys']['maxItems'],100)

    def test_manager_can_cover_more_than_24_workstreams_without_dispatch_failure(self):
        p=plan()
        for i in range(24):
            p['workstreams'].append({**p['workstreams'][1],'key':f'material-aspect-{i}'})
        keys=[w['key'] for w in p['workstreams'] if w['channel']=='owner']
        self.assertEqual(len(keys),25)
        def provider(s,j,*args):
            if j['channel']=='owner':return response(decisions=[],status='complete')
            current=deepcopy(p)
            current['expected_revision']=s.get('coordination_plan',{}).get('revision',0)
            if j['trigger']=='manager_results':
                for w in current['workstreams']:
                    if w['key'] in keys:w['status']='complete'
                return response(decisions=[],status='blocked',coordination_plans=[current])
            return response(decisions=[],status='active',coordination_plans=[current],assignments=[{
                'task':'Compare the related material aspects in one bounded review.',
                'model':'fixture-model','model_reason':'Fixture task with no real model calls.','workstream_keys':keys}])
        runtime=self.runtime(provider);runtime.submit('lamp','orchestrator','Coordinate the larger plan')
        saved=self.wait_for(lambda s:len(s['jobs'])==3 and all(j['status']=='complete' for j in s['jobs']))
        manager=next(j for j in saved['jobs'] if j['channel']=='owner')
        self.assertEqual(manager['workstream_keys'],keys)
        self.assertTrue(all(w['status']=='complete' for w in saved['coordination_plan']['workstreams'] if w['key'] in keys))
        self.assertFalse(saved['jobs'][0]['assignment_errors'])
