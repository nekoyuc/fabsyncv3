"""Project alignment, stale-write protection and safe coordination handoff."""
from copy import deepcopy
import json
import threading

from fab_sync.web.context import build_context, ContextLimitError
from fab_sync.web.framework import initial, aligned, save, review, editorial_correction
from fab_sync.web.agents import result_schema
from test_web import WebFixture, response


class FrameworkTests(WebFixture):
    def content(self):
        requirement = self.workspace.snapshot('lamp')['requirements'][0]['id']
        return {'purpose':'Reduce the effort of useful studio lighting.',
            'scope':'A reading lamp; exact appearance is still proposed.',
            'priorities':'Useful lighting before ornamental refinement.',
            'resources':'Budget, target date and token allowance are unknown. Bound each study.',
            'checkpoint':'Review a useful light concept and missing evidence before detailed engineering.',
            'goals':[{'id':'g1','title':'Useful light','outcome':'Light the reading surface.',
                      'validation':'Human inspection in the room; not yet demonstrated.',
                      'requirement_ids':[requirement]}], 'sources':[]}

    def put(self, revision=0, content=None):
        self.workspace.action('lamp','framework',{'operation':'save','expected_revision':revision,
                                                 'content':content or self.content()})

    def align(self, revision=1):
        self.workspace.action('lamp','framework',{'operation':'align','expected_revision':revision})

    def test_fresh_and_legacy_projects_expose_missing_alignment_without_inventing_goals(self):
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['framework']['revision'],0)
        self.assertEqual(s['framework']['content']['goals'],[])
        self.workspace.mutate('lamp',lambda s:s.pop('framework'))
        self.assertFalse(aligned(self.workspace.snapshot('lamp')))
        created=self.workspace.create('new-lamp','A new lamp idea')
        self.assertEqual(created['framework']['content']['scope'],'A new lamp idea')
        self.assertEqual(created['framework']['content']['purpose'],'')

    def test_human_alignment_is_separate_from_scope_verification_and_pause(self):
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause','paused_at':'2026-01-01T00:00:00Z'}))
        before=self.workspace.snapshot('lamp')
        self.put();self.align()
        after=self.workspace.snapshot('lamp')
        self.assertTrue(aligned(after))
        self.assertTrue(after['framework']['needs_coordination_review'])
        for key in ('requirements','milestones','metrics','jobs','project_control'):
            self.assertEqual(before[key],after[key])
        c=self.content();c['purpose']='Changed purpose'
        self.put(1,c)
        changed=self.workspace.snapshot('lamp')['framework']
        self.assertEqual(changed['revision'],2)
        self.assertIsNone(changed['aligned_revision'])
        self.assertEqual(changed['history'][0]['aligned_revision'],1)
        with self.assertRaisesRegex(ValueError,'changed'):
            self.put(1)

    def test_invalid_and_incomplete_framework_cannot_be_aligned(self):
        with self.assertRaisesRegex(ValueError,'before alignment'):
            self.workspace.action('lamp','framework',{'operation':'align','expected_revision':0})
        bad=self.content();bad['goals'][0]['requirement_ids']=['missing']
        with self.assertRaisesRegex(ValueError,'existing project requirements'):
            self.put(content=bad)
        bad=self.content();bad['sources']=[{'kind':'artifact','target':'../outside.md','label':'Outside'}]
        with self.assertRaises(ValueError):self.put(content=bad)
        self.assertEqual(self.workspace.snapshot('lamp')['framework']['revision'],0)

    def test_optional_provenance_roundtrips_in_context_and_strict_agent_schema(self):
        content=self.content();content['source_note']='Reconciled from the original brief.'
        self.put(content=content)
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['framework']['content'],content)
        context=json.loads(build_context(s,{'id':'ctx','channel':'owner','role':'manager','prompt':'Read'},
            writable_roots=[str(self.project)],local_skills=[],models=[]).text)
        self.assertEqual(context['framework']['content']['source_note'],content['source_note'])
        schema=result_schema('orchestrator')['properties']['framework_proposals']['items']['properties']['content']
        self.assertIn('source_note',schema['required'])
        bad=self.content();bad['source_note']=42
        with self.assertRaisesRegex(ValueError,'source note'):
            self.put(1,bad)

    def editorial_manifest(self):
        s=self.workspace.snapshot('lamp')
        r=s['requirements'][0]
        return {'expected_revision':s['framework']['revision'], 'reason':'Remove obsolete proposal label; agreed scope is unchanged.',
            'prompt':'Please improve the framework readability and explain accepted scope.',
            'framework_changes':[{'field':'source_note','before':'','after':'Reconciled from saved direction.'}],
            'requirement_changes':[{'id':r['id'],'expected_status':r['status'], 'before':r['text'],'after':'A beautiful lamp.'}]}

    def test_editorial_correction_preserves_alignment_scope_and_saved_originals(self):
        self.put();self.align()
        self.workspace.mutate('lamp',lambda s:s['requirements'][0].update(status='accepted',
            reviewed_at='2026-01-01T00:00:00Z',reviewed_by='Human designer'))
        before=self.workspace.snapshot('lamp')
        manifest=self.editorial_manifest()
        self.workspace.mutate('lamp',lambda s:editorial_correction(s,manifest,self.project))
        after=self.workspace.snapshot('lamp')
        for key in ('jobs','project_control','metrics','parts','milestones','decisions','chats'):
            self.assertEqual(before.get(key),after.get(key))
        for key in ('revision','aligned_revision','aligned_at','aligned_by','needs_coordination_review','tracking','history'):
            self.assertEqual(before['framework'].get(key),after['framework'].get(key))
        previous,current=before['requirements'][0],deepcopy(after['requirements'][0])
        self.assertEqual(current.pop('editorial_history')[0]['before'],previous['text'])
        current['text']=previous['text'];self.assertEqual(current,previous)
        record=after['framework']['editorial_history'][-1]
        self.assertEqual(record['prompt'],manifest['prompt'])
        self.assertEqual(record['changes'][-1]['before'],previous['text'])
        self.assertTrue(aligned(after))

    def test_editorial_manifest_rejects_stale_text_or_status_and_busy_tasks_atomically(self):
        self.put();self.align()
        for bad_field,bad_value in [('before','stale text'),('expected_status','retired')]:
            manifest=self.editorial_manifest();manifest['requirement_changes'][0][bad_field]=bad_value
            before=self.workspace.snapshot('lamp')
            with self.assertRaisesRegex(ValueError,'wording or scope decision changed'):
                self.workspace.mutate('lamp',lambda s:editorial_correction(s,manifest,self.project))
            self.assertEqual(before,self.workspace.snapshot('lamp'))
        manifest=self.editorial_manifest();manifest['framework_changes'][0]['before']='stale'
        with self.assertRaisesRegex(ValueError,'source changed'):
            self.workspace.mutate('lamp',lambda s:editorial_correction(s,manifest,self.project))
        for collection in ('jobs','guide_jobs'):
            s=self.workspace.snapshot('lamp');s.setdefault(collection,[]).append({'status':'running'})
            with self.assertRaisesRegex(ValueError,'tasks to finish'):
                editorial_correction(s,self.editorial_manifest(),self.project)

    def test_orchestrator_proposes_without_overwriting_human_alignment(self):
        self.put();self.align()
        baseline=self.workspace.snapshot('lamp')
        proposed=self.content();proposed['priorities']='A changed proposed priority.'
        self.workspace.mutate('lamp',lambda s:save(s,{'expected_revision':1,'content':proposed,'reason':'New feasibility evidence'},self.project,actor='Orchestrator',proposal=True))
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['framework']['content'],baseline['framework']['content'])
        self.assertTrue(aligned(s))
        self.workspace.action('lamp','framework',{'operation':'adopt-proposal','expected_revision':1,
                                                'expected_proposal':s['framework']['proposal']['token']})
        s=self.workspace.snapshot('lamp')
        self.assertEqual(s['framework']['content'],proposed)
        self.assertFalse(aligned(s))
        self.assertEqual(s['requirements'],baseline['requirements'])

    def tracking(self, **changes):
        return {'expected_revision':1,'focus':'Imaging baseline', 'rationale':'Resolve the useful-light goal first.',
                'progress':'No actual light trial yet.', 'resource_note':'Spend and tokens remain unknown.',
                'checkpoint':'Review one useful outcome before more detail.', 'held_tasks':[], **changes}

    def test_manager_cannot_update_framework_and_bad_review_is_atomic(self):
        runtime=self.runtime(lambda *args:response())
        with self.assertRaisesRegex(ValueError,'Only the orchestrator'):
            runtime._validate(response(framework_reviews=[self.tracking()]),{'channel':'owner'})
        self.workspace.mutate('lamp',lambda s:s['jobs'].append({'id':'held','channel':'owner','status':'held'}))
        before=self.workspace.snapshot('lamp')
        bad=self.tracking(held_tasks=[{'id':'held','action':'continue','reason':'Relevant goal'},
                                       {'id':'missing','action':'cancel','reason':'Invalid'}])
        with self.assertRaises(ValueError):
            review(before,bad,{'channel':'orchestrator','id':'review'})
        self.assertEqual(before,self.workspace.snapshot('lamp'))
        self.assertEqual(result_schema('research')['properties']['framework_reviews']['maxItems'],0)
        self.assertEqual(result_schema('orchestrator')['properties']['framework_reviews']['minItems'],1)

    def test_unaligned_project_can_coordinate_alignment_but_cannot_start_managers(self):
        runtime=self.runtime(lambda *args:response(decisions=[],assignments=[]),framework_aligned=False)
        with self.assertRaisesRegex(ValueError,'Align the project framework'):
            runtime.submit('lamp','owner','Detailed work')
        job=runtime.start_project('lamp')
        self.wait_for(lambda s:any(j['id']==job['id'] and j['status']=='complete' for j in s['jobs']))
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']),1)

    def test_initial_agent_proposal_is_saved_for_human_review_and_cannot_dispatch_work(self):
        proposal={'expected_revision':0,'content':self.content(),'reason':'Reconciled the project brief and saved scope.'}
        tracking=self.tracking(expected_revision=0,focus='Establish alignment')
        assignment={'task':'Detailed investigation','model':'fixture','model_reason':'Fixture'}
        runtime=self.runtime(lambda *args:response(decisions=[],framework_proposals=[proposal],
            framework_reviews=[tracking],assignments=[assignment]),framework_aligned=False)
        runtime.start_project('lamp')
        s=self.wait_for(lambda s:bool(s['jobs'][0].get('assignment_dispatch_complete')))
        self.assertEqual(len(s['jobs']),1)
        self.assertEqual(s['framework']['revision'],0)
        self.assertEqual(s['framework']['proposal']['content'],self.content())
        self.assertIsNone(s['framework']['aligned_revision'])
        self.assertEqual(s['framework']['tracking']['framework_revision'],0)
        self.assertEqual(len(s['framework']['reviews']),1)
        self.assertTrue(s['jobs'][0]['assignment_errors'])

    def test_newer_human_framework_prevents_stale_tracking_and_assignments(self):
        self.put();self.align()
        entered,release=threading.Event(),threading.Event()
        self.addCleanup(release.set)
        def provider(*args):
            entered.set();release.wait(3)
            return response(decisions=[],framework_reviews=[self.tracking()],assignments=[{
                'task':'Old priority','model':'fixture','model_reason':'Fixture'}])
        runtime=self.runtime(provider,framework_aligned=False)
        runtime.start_project('lamp');self.assertTrue(entered.wait(2))
        content=self.content();content['priorities']='New human priority.'
        self.put(1,content);self.align(2);release.set()
        s=self.wait_for(lambda s:bool(s['jobs'][0].get('assignment_dispatch_complete')))
        self.assertEqual(len(s['jobs']),1)
        self.assertEqual(s['framework']['revision'],2)
        self.assertIsNone(s['framework']['tracking'])
        self.assertTrue(any(a['title']=='Framework review deferred' for a in s['activity']))

    def test_resume_waits_for_alignment_then_orchestrator_review_before_held_manager(self):
        self.put()
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause','paused_at':'2026-01-01T00:00:00Z'}))
        self.workspace.mutate('lamp',lambda s:s['jobs'].append({'id':'held','channel':'owner','role':'manager',
            'depth':1,'parent':None,'prompt':'Review useful lighting','status':'held','created_at':'2026-01-01T00:00:00Z'}))
        calls=[]
        def provider(state,job,*args):
            calls.append(job['channel'])
            if job['channel']=='orchestrator':
                self.assertEqual(next(j for j in state['jobs'] if j['id']=='held')['status'],'held')
                return response(decisions=[],framework_reviews=[self.tracking(held_tasks=[
                    {'id':'held','action':'continue','reason':'Necessary useful-light evidence; one bounded review.'}])])
            return response(decisions=[])
        runtime=self.runtime(provider,framework_aligned=False)
        with self.assertRaisesRegex(ValueError,'align the project framework'):
            runtime.resume_project('lamp')
        self.align()
        jobs=runtime.resume_project('lamp')
        self.assertEqual(jobs[0]['trigger'],'framework_alignment')
        s=self.wait_for(lambda s:next(j for j in s['jobs'] if j['id']=='held')['status']=='complete')
        self.assertEqual(calls[:2],['orchestrator','designing'])
        self.assertEqual(s['framework']['tracking']['framework_revision'],1)
        self.assertEqual(s['requirements'][0]['status'],'proposed')

    def test_framework_is_exact_mandatory_agent_context_despite_large_history(self):
        self.put()
        s=self.workspace.snapshot('lamp');s['chats']['research']=[{'role':'human','text':'old '*10000}]
        job={'id':'ctx','channel':'owner','role':'manager','prompt':'Inspect a light'}
        result=build_context(s,job,writable_roots=[str(self.project)],local_skills=[],models=[],max_chars=16000)
        context=json.loads(result.text)
        self.assertEqual(context['framework']['content'],s['framework']['content'])
        self.assertNotIn('history',context['framework'])
        self.assertLessEqual(len(result.text),16000)
        s['framework']['content']['purpose']='P'*20000
        with self.assertRaises(ContextLimitError):
            build_context(s,job,writable_roots=[str(self.project)],local_skills=[],models=[],max_chars=16000)

    def test_stale_framework_review_preserves_tracking_and_deferred_work(self):
        runtime=self.runtime(lambda *args:response())
        s=self.workspace.snapshot('lamp');s['jobs'].append({'id':'held','status':'held','channel':'owner'})
        review(s,self.tracking(held_tasks=[{'id':'held','action':'defer','reason':'No imaging evidence yet.'}]),{'channel':'orchestrator','id':'review'})
        self.assertTrue(s['jobs'][-1]['framework_deferred'])
        before=deepcopy(s['framework']['tracking'])
        with self.assertRaisesRegex(ValueError,'changed'):
            review(s,self.tracking(expected_revision=0),{'channel':'orchestrator','id':'stale'})
        self.assertEqual(s['framework']['tracking'],before)
