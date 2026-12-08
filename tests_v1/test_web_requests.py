from copy import deepcopy

from coordination_fixture import plan
from fab_sync.web.coordination import apply_plan
from fab_sync.web.requests import apply_updates, create, record_response
from fab_sync.web.agents import result_schema
from test_web import WebFixture, response


def update(d, action='refresh', **values):
    return {'authority_area':'personal_preference','id': d['id'], 'expected_revision': d.get('request_revision', 1),
        'expected_response_at': d.get('answered_at') or '', 'action': action,
        'reason': 'Received arrival confirmation; the cable description is still missing.',
        'headline': 'Share the supplied cable description',
        'summary': 'Share only the existing cable photo or description; do not repeat receipt confirmation.',
        'detail': 'An unavailable report is useful. Do not connect or test anything.',
        'options': [], 'references': [], 'timing': 'next_access', 'when': 'At next access to the package; no urgent deadline.', **values}


class HumanRequestTests(WebFixture):
    job = {'id': 'review', 'channel': 'orchestrator'}

    def seed(self, linked=True):
        def seed(s):
            if linked:
                p = plan();p['prerequisites'][0]['timing'] = 'event'
                apply_plan(s, p, self.job)
                d = s['decisions'][0]
            else:
                d = create(s, {'authority_area':'personal_preference','headline':'Which finish?', 'summary':'Choose a finish.', 'detail':'Oak or ash.', 'options':['Oak','Ash'], 'references':[]}, 'designing')
            record_response(s, d, 'Arrived, but I cannot describe the cable yet.', revision=1,
                            at='2026-10-18T10:00:00Z', job_id='answer-review')
        self.workspace.mutate('lamp', seed)
        return self.workspace.snapshot('lamp')['decisions'][0]

    def assess(self, u, p=None):
        def save(s):
            if p:apply_plan(s, p, self.job, request_updates=[u])
            apply_updates(s, [u], self.job)
        return self.workspace.mutate('lamp', save)

    def test_partial_response_refreshes_same_request_and_preserves_instruction_and_answer_history(self):
        d = self.seed();old_answer = d['answer'];u = update(d)
        self.assess(u, plan(1));s = self.workspace.snapshot('lamp');d = s['decisions'][0]
        self.assertEqual(len(s['decisions']), 1)
        self.assertEqual(d['request_revision'], 2)
        self.assertEqual(d['status'], 'pending')
        self.assertEqual(d['request_view']['label'], 'Follow-up requested')
        self.assertEqual(d['responses'][0]['answer'], old_answer)
        self.assertEqual([i['revision'] for i in d['instruction_history']], [1,2])
        self.assertEqual(s['coordination_plan']['prerequisites'][0]['action'], d['summary'])
        self.assertEqual(s['coordination_history'][-1], s['coordination_plan'])
        self.assess(u)  # Exactly repeated output does not create another revision.
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['request_revision'], 2)
        p = deepcopy(s['coordination_plan']);p['expected_revision'] = p.pop('revision')
        self.workspace.mutate('lamp', lambda s:apply_plan(s,p,self.job))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['request_revision'],2)

    def test_answered_request_is_not_reopened_by_repeating_or_rewording_a_plan(self):
        d = self.seed();p = plan(1);p['prerequisites'][0]['action'] = 'Please send the missing cable evidence.'
        self.workspace.mutate('lamp', lambda s:apply_plan(s,p,self.job))
        saved = self.workspace.snapshot('lamp')['decisions'][0]
        self.assertEqual(saved['status'],'answered')
        self.assertEqual(saved['request_view']['state'],'submitted')
        self.assertEqual(saved['summary'],d['summary'])
        self.assertTrue(saved['request_view']['assessment_needed'])

    def test_old_form_and_stale_agent_assessment_are_atomic_and_keep_saved_history(self):
        d = self.seed();self.assess(update(d),plan(1));before = self.workspace.snapshot('lamp')
        runtime = self.runtime(lambda *args:response())
        for answers in ([{'id':d['id'],'answer':'Old form','revision':1}], [{'id':d['id'],'answer':'Old client'}]):
            with self.assertRaisesRegex(ValueError,'instructions changed'):
                runtime.answer_decisions('lamp',answers,'stale-form')
            self.assertEqual(self.workspace.snapshot('lamp')['decisions'],before['decisions'])
        newer = before['decisions'][0]
        self.workspace.mutate('lamp',lambda s:record_response(s,s['decisions'][0],'Cable is USB-C.',revision=2,at='2026-10-18T11:00:00Z'))
        saved = self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'reply changed'):
            self.assess(update(newer,reason='A different old assessment.'))
        self.assertEqual(self.workspace.snapshot('lamp'),saved)

    def test_pending_instruction_change_increments_revision_and_identical_plan_does_not(self):
        self.workspace.mutate('lamp',lambda s:apply_plan(s,plan(),self.job))
        self.workspace.mutate('lamp',lambda s:apply_plan(s,plan(1),self.job))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['request_revision'],1)
        p = plan(2);p['prerequisites'][0]['completion'] = 'Cable photograph and receipt confirmation.'
        self.workspace.mutate('lamp',lambda s:apply_plan(s,p,self.job))
        self.assertEqual(self.workspace.snapshot('lamp')['decisions'][0]['request_revision'],2)

    def test_resolve_requires_consistent_dependency_plan_and_keeps_the_human_answer(self):
        d = self.seed();before = self.workspace.snapshot('lamp')
        with self.assertRaisesRegex(ValueError,'prerequisite'):
            self.assess(update(d,'resolve'))
        self.assertEqual(self.workspace.snapshot('lamp'),before)
        p = plan(1);p['prerequisites'][0].update(status='resolved',references=[{'kind':'decision','target':d['id'],'label':'Human disposition'}]);p['workstreams'][0]['status']='deferred'
        self.assess(update(d,'resolve',reason='Human reported that the cable evidence is unavailable; assess an alternative.'),p)
        final = self.workspace.snapshot('lamp')['decisions'][0]
        self.assertEqual(final['answer'],d['answer'])
        self.assertEqual(final['request_view']['state'],'resolved')
        self.assertTrue(final['assessments'])

    def test_generic_question_uses_same_followup_and_pause_and_idempotent_submission(self):
        d = self.seed(linked=False);self.assess(update(d));d = self.workspace.snapshot('lamp')['decisions'][0]
        self.workspace.mutate('lamp',lambda s:s.update(project_control={'last_action':'pause','paused_at':'2026-10-18T00:00:00Z'}))
        runtime = self.runtime(lambda *args:response())
        a = [{'id':d['id'],'answer':'The cable description is attached.','revision':2}]
        job = runtime.answer_decisions('lamp',a,'new-answer')
        self.assertEqual(job['status'],'held')
        self.assertEqual(runtime.answer_decisions('lamp',a,'new-answer')['id'],job['id'])
        s = self.workspace.snapshot('lamp')
        self.assertEqual(len(s['decisions'][0]['responses']),2)
        self.assertEqual(s['decisions'][0]['request_view']['state'],'submitted')
        self.assertFalse(s['decisions'][0]['request_view']['assessment_needed'])
        self.assertEqual(s['project_status']['state'],'paused')

    def test_managers_cannot_refresh_requests_and_defer_needs_conditional_timing(self):
        d = self.seed(linked=False);runtime = self.runtime(lambda *args:response())
        with self.assertRaisesRegex(ValueError,'Only the orchestrator'):
            runtime._validate(response(request_updates=[update(d)]),{'channel':'owner'})
        with self.assertRaisesRegex(ValueError,'deferred request'):
            self.assess(update(d,'defer',timing='now'))
        self.assertEqual(result_schema('designing')['properties']['request_updates']['maxItems'],0)

    def test_legacy_answer_history_is_retained_without_reopening_other_decisions(self):
        def seed(s):
            apply_plan(s,plan(),self.job)
            d=s['decisions'][0]
            for key in ('request_state','request_revision','instruction_history','responses'):d.pop(key,None)
            d.update(status='answered',answer='Partial legacy reply',answered_at='2026-10-17T00:00:00Z')
            s['decisions'].append({'authority_area':'personal_preference','id':'old','channel':'owner','status':'answered','headline':'Old question','summary':'Old','options':[],'answer':'Already done'})
        self.workspace.mutate('lamp',seed);d=self.workspace.snapshot('lamp')['decisions'][0]
        self.assess(update(d),plan(1));s=self.workspace.snapshot('lamp')
        self.assertEqual(s['decisions'][0]['responses'][0]['answer'],'Partial legacy reply')
        self.assertEqual(s['decisions'][1]['request_view']['state'],'resolved')
        self.assertEqual(s['decisions'][1]['status'],'answered')

    def test_real_runtime_routes_partial_and_complete_replies_through_one_question(self):
        self.workspace.mutate('lamp',lambda s:create(s,{'authority_area':'personal_preference','headline':'Which finish?', 'summary':'Choose a finish.', 'detail':'Give enough context.', 'options':[], 'references':[]},'designing'))
        def provider(s,j,*args):
            d=s['decisions'][0]
            return response(decisions=[], request_updates=[update(d,'refresh' if d['request_revision']==1 else 'resolve')])
        runtime=self.runtime(provider);d=self.workspace.snapshot('lamp')['decisions'][0]
        runtime.answer_decisions('lamp',[{'id':d['id'],'revision':1,'answer':'Partial answer'}],'first')
        s=self.wait_for(lambda s:s['decisions'][0].get('request_revision')==2)
        self.assertEqual(s['decisions'][0]['status'],'pending')
        runtime.answer_decisions('lamp',[{'id':d['id'],'revision':2,'answer':'Complete answer'}],'second')
        s=self.wait_for(lambda s:s['decisions'][0]['request_view']['state']=='resolved')
        self.assertEqual(len(s['decisions']),1)
        self.assertEqual([r['answer'] for r in s['decisions'][0]['responses']],['Partial answer','Complete answer'])
        self.assertEqual(len(s['jobs']),2)

    def test_omitted_assessment_is_visible_team_work_without_a_retry_loop(self):
        self.workspace.mutate('lamp',lambda s:create(s,{'authority_area':'personal_preference','headline':'Evidence?', 'summary':'Share it.', 'detail':'Existing only.', 'options':[], 'references':[]},'research'))
        runtime=self.runtime(lambda *args:response(decisions=[]));d=self.workspace.snapshot('lamp')['decisions'][0]
        runtime.answer_decisions('lamp',[{'id':d['id'],'revision':1,'answer':'Some evidence'}],'one')
        s=self.wait_for(lambda s:s['jobs'][0]['status']=='complete')
        self.assertTrue(s['decisions'][0]['request_view']['assessment_needed'])
        self.assertEqual(s['decisions'][0]['request_view']['label'],'Team assessment needed')
        self.assertTrue(any(a['title']=='Human responses need team assessment' for a in s['activity']))
        self.assertEqual(len(s['jobs']),1)

    def test_reassignment_withdraws_the_human_request_without_inventing_a_human_reply(self):
        d=self.seed();p=plan(1);p['prerequisites'][0].update(owner_type='team',owner='Execution manager')
        self.workspace.mutate('lamp',lambda s:apply_plan(s,p,self.job))
        saved=self.workspace.snapshot('lamp')['decisions'][0]
        self.assertEqual(saved['request_view']['state'],'withdrawn')
        self.assertEqual(saved['answer'],d['answer'])
        self.assertEqual(len(saved['responses']),1)
