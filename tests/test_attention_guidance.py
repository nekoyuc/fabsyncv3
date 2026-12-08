"""Human-review records need no filler explanation or compulsory presentation shape."""
from test_web import WebFixture, response
from fab_sync.web.workspace import Workspace
from fab_sync.web.outcome_runtime import OutcomeRuntime
from fab_sync.web.coordination import apply_plan
from coordination_fixture import plan


class AttentionGuidanceTests(WebFixture):
    def setUp(self):
        super().setUp()
        (self.repo/'state/v3.json').write_text('{}')
        self.workspace=Workspace(self.repo)

    def test_self_contained_question_and_information_update_need_no_filler_detail(self):
        def provider(*args):
            return response(decisions=[{'authority_area':'personal_preference','headline':'Which finish do you prefer?',
                'summary':'Choose a finish for the next concept.', 'detail':'',
                'options':['Warm','Neutral'],'action_type':'preference'}],
                information_reviews=[{'headline':'The sample is saved','summary':'The sample is ready to inspect.',
                                      'detail':'','references':[]}])
        runtime=OutcomeRuntime(self.workspace,provider)
        self.addCleanup(runtime.close)
        runtime.submit('lamp','orchestrator','Prepare the human review.')
        state=self.wait_for(lambda s:bool(s['jobs']) and s['jobs'][0]['status']=='complete')
        self.assertEqual(state['decisions'][0]['detail'],'')
        self.assertEqual(state['information_reviews'][0]['detail'],'')
        self.assertEqual(len(state['jobs']),1)

    def test_dependency_handoff_does_not_generate_generic_context_filler(self):
        self.workspace.mutate('lamp',lambda s:apply_plan(s,plan(),{'id':'report','channel':'orchestrator'}))
        state=self.workspace.snapshot('lamp')
        self.assertEqual(state['decisions'][0]['detail'],'')
        self.assertIn('report',state['decisions'][0]['summary'])
        self.assertTrue(state['decisions'][0]['human_action']['completion'])

