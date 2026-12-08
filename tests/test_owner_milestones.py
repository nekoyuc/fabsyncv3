"""Native owner milestones keep local progress separate from review obligations."""
from threading import Event

import test_v3_stage1 as stage1
from test_v3_stage1 import action, disposition, reference, report, update
from test_web import WebFixture
from framework_fixture import aligned_fixture
from fab_sync.web import coordination
from fab_sync.web.owner_wake import owner_wake_status
from fab_sync.web.v3_protocol import normalize, schema


def assignment(*, continues='', completion_scope='outcome'):
    return action('assign', task='Deliver and inspect the editable wing attachment.',
        model='fixture-model', model_reason='A disposable milestone verification task.',
        workstream_keys=['design'], continues_task_id=continues, effort_limit_seconds=120,
        expected_scope_revision=1, completion_scope=completion_scope)


def activity(key, title, status, *, depends_on=(), waiting_for=''):
    return {'key': key, 'title': title, 'status': status, 'depends_on': list(depends_on),
        'waiting_for': waiting_for, 'references': [reference()] if status == 'complete' else []}


def workflow(revision, *activities):
    return action('update_workflow', expected_revision=revision, activities=list(activities),
        independent_work='Advance digital work on the attachment within the same outcome and allowance.')


def disposition_handoff(state, job, decision):
    return action('review_handoff', task_id=job['review_for'],
        expected_framework_revision=state['framework']['revision'],
        expected_scope_revision=state['outcomes']['design']['scope_revision'],
        disposition=decision, reason='The current saved evidence supports this exact handoff disposition.',
        references=[reference()])


class OwnerMilestoneTests(WebFixture):
    owner = stage1.Stage1Tests.owner
    runtime = stage1.Stage1Tests.runtime
    settled = stage1.Stage1Tests.settled

    def setUp(self):
        super().setUp()

        def baseline(state):
            aligned_fixture(state)
            state['requirements'][0]['status'] = 'accepted'

        self.workspace.mutate('lamp', baseline)
        self.owner()
        self.output = self.project / reference()['target']
        self.output.parent.mkdir(parents=True, exist_ok=True)
        self.output.write_text('Saved provisional digital evidence.')

    def test_native_assignment_cannot_request_a_generic_shared_boundary_review(self):
        actions = schema('orchestrator')['properties']['actions']['items']['anyOf']
        payload = next(item['properties']['value'] for item in actions
            if item['properties']['kind']['enum'] == ['assign'])
        self.assertNotIn('on_completion', payload['properties'])
        self.assertEqual(payload['properties']['completion_scope']['enum'], ['outcome', 'bounded_contribution'])
        new_assignment = assignment()
        normalized = normalize(report(new_assignment), {'channel': 'orchestrator'})['assignments'][0]
        self.assertTrue(normalized['owner_milestone'])
        self.assertNotIn('on_completion', normalized)
        new_assignment['value']['on_completion'] = {
            'action': 'orchestrator_review', 'reason': 'Choose useful next work.', 'boundary': 'shared_boundary'}
        with self.assertRaisesRegex(ValueError, 'on_completion'):
            normalize(report(new_assignment), {'channel': 'orchestrator'})

    def install_later_fit_gate(self):
        def install(state):
            row = state['outcomes']['design']
            work = {key: row[key] for key in ('key', 'title', 'owner', 'success_criteria', 'constraints',
                'interfaces', 'goal_ids', 'requirement_ids', 'tags', 'work_kind')}
            work.update(status='deferred', reason='Physical fit still needs existing evidence.',
                next_step='Check physical fit when the existing measurement returns.',
                expected_scope_revision=row['scope_revision'], prerequisite_keys=[])
            gate = {'key': 'actual-offset', 'title': 'Actual wing offset', 'owner': 'Workshop operator',
                'owner_type': 'external', 'action': 'Return the already-requested mounting offset.',
                'completion': 'A recorded offset for the actual part.', 'when': 'Before final physical fit.',
                'timing': 'next_access', 'status': 'open', 'references': [],
                'applies_to': [{'outcome_key': 'design', 'activity': 'final-fit'}]}
            coordination.apply_plan(state, {'expected_revision': 0, 'summary': 'Keep the live fit gate narrow.',
                'workstreams': [work], 'prerequisites': [gate]}, {'id': 'fit-gate', 'channel': 'orchestrator'})
            row.update(goal_attainment='progress', exists='Existing outcome evidence.',
                next_step='Wait for mounting offset before final physical fit.')
        self.workspace.mutate('lamp', install)

    def run_bounded_contribution(self, *, overclaim=False):
        self.install_later_fit_gate()
        initial = self.workspace.state_snapshot('lamp')['outcomes']['design']
        calls = []

        def provider(state, job, *_):
            calls.append(job['trigger'])
            if job['channel'] == 'orchestrator':
                contribution = assignment(completion_scope='bounded_contribution')
                contribution['value']['task'] = ('Check the retained digital records and save a provisional shape '
                    'recommendation. The physical fit gate already has an owner.')
                return report(contribution)
            self.assertEqual(job['completion_scope'], 'bounded_contribution')
            if overclaim and 'Your action report was rejected:' not in job['prompt']:
                return report(update())
            if overclaim:
                self.assertIn('Use goal_attainment=progress for the standing outcome', job['prompt'])
            return report(update(attained='progress'), headline='Records-only assessment complete')

        runtime = self.runtime(provider)
        runtime.submit('lamp', 'orchestrator', 'Assign the records-only contribution.')
        self.wait_for(lambda state: len(state['jobs']) >= 2 and self.settled(state), seconds=8)
        runtime.check_communications('lamp')
        state = self.workspace.state_snapshot('lamp')
        self.assertEqual(calls, ['chat', 'outcome_followup'] + (['outcome_followup'] if overclaim else []))
        job = state['jobs'][-1]
        self.assertEqual(job['status'], 'complete', job.get('error'))
        self.assertEqual(job['completion_result']['goal_attainment'], 'progress')
        self.assertEqual(job['headline'], 'Records-only assessment complete')
        self.assertNotIn('completion_handoff', job)
        self.assertNotIn('execution_reconciliation_id', job)
        self.assertEqual(state['outcomes']['design'], initial)
        self.assertEqual(state['coordination_plan']['prerequisites'][0]['status'], 'open')
        self.assertEqual(owner_wake_status(state, 'design'), (None, 'unavailable'))

    def test_bounded_contribution_finishes_without_closing_or_releasing_the_outcome(self):
        self.run_bounded_contribution()

    def test_bounded_claim_correction_preserves_saved_work_and_later_physical_gate(self):
        self.run_bounded_contribution(overclaim=True)

    def test_bounded_progress_continues_in_its_own_scope_and_effort_account(self):
        self.install_later_fit_gate()
        calls = []

        def provider(state, job, *_):
            calls.append(job['trigger'])
            if job['channel'] == 'orchestrator':
                return report(assignment(completion_scope='bounded_contribution'))
            self.assertEqual(job['completion_scope'], 'bounded_contribution')
            attempt = job.get('continuation_count', 0)
            self.output.write_text('Provisional result revision ' + str(attempt + 1))
            if attempt < 2:
                return report(update(attained='progress'),
                    action('continue', prompt='Check another digital variant in the saved comparison.'), status='active')
            return report(update(attained='progress'))

        runtime = self.runtime(provider)
        runtime.submit('lamp', 'orchestrator', 'Assign the bounded digital comparison.')
        self.wait_for(lambda state: len(state['jobs']) >= 4 and self.settled(state), seconds=8)
        runtime.check_communications('lamp')
        state = self.workspace.state_snapshot('lamp')
        self.assertEqual(calls, ['chat', 'outcome_followup', 'local_continuation', 'local_continuation'])
        first, second, third = state['jobs'][1:]
        self.assertEqual(second['continuation_of'], first['id'])
        self.assertEqual(third['continuation_of'], second['id'])
        self.assertEqual(len({job['effort_account_id'] for job in (first, second, third)}), 1)
        self.assertEqual(third['status'], 'complete', third.get('error'))
        self.assertEqual(state['coordination_plan']['prerequisites'][0]['status'], 'open')

    def test_completion_review_waits_for_achieved_milestone_after_local_corrections(self):
        calls = []
        first_fit = activity('first-fit', 'Inspect the wing fit', 'complete')
        correct = activity('correct', 'Correct the wing attachment', 'complete', depends_on=['first-fit'])

        def provider(state, job, *_):
            calls.append(job['trigger'])
            if job['trigger'] == 'chat':
                return report(assignment())
            if job['trigger'] == 'outcome_followup':
                self.output.write_text('W01 reveals a reversible fit conflict.')
                return report(update(attained='progress'),
                    action('continue', prompt='Correct the wing attachment and inspect its fit.'))
            if job.get('continuation_count') == 1:
                self.output.write_text('W02 clears the modeled conflict. An exact digital check remains.')
                verify = activity('verify', 'Verify the complete attachment', 'ready', depends_on=['correct'])
                return report(update(attained='progress'), workflow(0, first_fit, correct, verify))
            if job.get('continuation_count') == 2:
                self.output.write_text('W03 is saved and checked against the accepted digital criteria.')
                verify = activity('verify', 'Verify the complete attachment', 'complete', depends_on=['correct'])
                return report(update(), workflow(1, first_fit, correct, verify))
            return report(disposition_handoff(state, job, 'accept_result'), disposition())

        runtime = self.runtime(provider)
        runtime.submit('lamp', 'orchestrator', 'Assign the complete wing attachment.')
        state = self.wait_for(lambda s: len(s['jobs']) >= 5 and self.settled(s), seconds=8)
        runtime.check_communications('lamp')
        state = self.workspace.snapshot('lamp')
        self.assertEqual(calls, ['chat', 'outcome_followup', 'local_continuation', 'local_continuation',
            'completion_checkpoint'])
        _, first, second, final, review = state['jobs']
        self.assertEqual(second['continuation_of'], first['id'])
        self.assertEqual(final['continuation_of'], second['id'])
        self.assertEqual(len({job['effort_account_id'] for job in (first, second, final)}), 1)
        for job in (first, second):
            self.assertTrue(job['owner_milestone'])
            self.assertEqual(job['on_completion']['action'], 'record_only')
            self.assertEqual(job['result_status'], 'complete')
            self.assertEqual(job['completion_result']['goal_attainment'], 'progress')
            self.assertNotIn('completion_handoff', job)
            self.assertEqual(state['owner_returns']['return:'+job['id']]['status'], 'recorded')
        self.assertEqual(review['review_for'], final['id'])
        self.assertEqual(final['completion_handoff']['status'], 'reviewed')
        self.assertEqual(state['outcomes']['design']['status'], 'complete')

    def test_named_activity_wait_and_escalation_leave_independent_work_runnable(self):
        def install_prerequisite(state):
            row = state['outcomes']['design']
            workstream = {key: row[key] for key in ('key', 'title', 'owner', 'success_criteria',
                'constraints', 'interfaces', 'goal_ids', 'requirement_ids', 'tags', 'work_kind')}
            workstream.update(status='ready', reason='Design the wing attachment.',
                next_step='Prepare the digital drawing while the fit observation is outstanding.',
                expected_scope_revision=row['scope_revision'], prerequisite_keys=[])
            prerequisite = {'key': 'actual-offset', 'title': 'Actual wing offset', 'owner': 'Client',
                'owner_type': 'human', 'action': 'Identify which retained measurement matches the mount.',
                'completion': 'A recorded mounting offset for the actual part.',
                'when': 'Before verifying final fit.', 'timing': 'next_access', 'status': 'open',
                'request_kind': 'observation', 'authority_area': None, 'references': [],
                'applies_to': [{'outcome_key': 'design', 'activity': 'final-fit'}]}
            coordination.apply_plan(state, {'expected_revision': 0, 'summary': 'Bind fit to the real offset.',
                'workstreams': [workstream], 'prerequisites': [prerequisite]},
                {'id': 'install-prerequisite', 'channel': 'orchestrator'})

        self.workspace.mutate('lamp', install_prerequisite)
        calls = []
        review_started = Event()
        final_fit = activity('final-fit', 'Verify final fit at the measured offset', 'blocked',
            waiting_for='actual-offset')
        question = 'Resolve which retained offset refers to the installed wing.'

        def provider(state, job, *_):
            calls.append(job['trigger'])
            if job['trigger'] == 'chat':
                return report(assignment())
            if job['trigger'] == 'outcome_followup':
                prepare = activity('drawing', 'Prepare the independent assembly drawing', 'ready')
                issue = {'kind': 'report_issue', 'value': {'kind': 'conflicting_evidence',
                    'activity_key': 'final-fit', 'recipient': 'orchestrator', 'decision_or_input': question,
                    'summary': 'The saved offset notes refer to different assemblies.', 'references': [reference()]}}
                return report(update(attained='progress'), workflow(0, final_fit, prepare), issue, status='active')
            if job['trigger'] == 'local_continuation':
                self.assertTrue(review_started.wait(3), 'The fit escalation was never dispatched.')
                self.wait_for(lambda s: any(j['trigger'] == 'outcome_issue' and j['status'] == 'complete'
                    for j in s['jobs']), seconds=3)
                drawing = self.output.with_name('assembly-drawing.txt')
                drawing.write_text('The assembly drawing is ready. Final fit still needs the actual offset.')
                drawing_ref = reference(str(drawing.relative_to(self.project)))
                prepared = activity('drawing', 'Prepare the independent assembly drawing', 'complete')
                prepared['references'] = [drawing_ref]
                return report(update(attained='progress', refs=[drawing_ref]), workflow(1, final_fit, prepared),
                    status='needs_input')
            self.assertEqual(job['trigger'], 'outcome_issue')
            review_started.set()
            return report(disposition('working'))

        runtime = self.runtime(provider)
        runtime.submit('lamp', 'orchestrator', 'Assign the wing attachment with a later measurement gate.')
        state = self.wait_for(lambda s: len(s['jobs']) >= 4 and self.settled(s), seconds=8)
        self.assertTrue(all(job['status'] == 'complete' for job in state['jobs']),
            [(job['trigger'], job.get('error', '')) for job in state['jobs'] if job['status'] != 'complete'])
        self.assertCountEqual(calls, ['chat', 'outcome_followup', 'local_continuation', 'outcome_issue'])
        jobs = {job['trigger']: job for job in state['jobs']}
        self.assertEqual(jobs['local_continuation']['continuation_of'], jobs['outcome_followup']['id'])
        self.assertEqual(jobs['outcome_issue']['parent'], jobs['outcome_followup']['id'])
        self.assertIn(question, jobs['outcome_issue']['prompt'])
        self.assertEqual(state['outcomes']['design']['status'], 'waiting')
        self.assertEqual(state['coordination_plan']['prerequisites'][0]['status'], 'open')
        self.assertEqual({step['key']: step['status'] for step in
            state['outcomes']['design']['workflow']['activities']}, {'final-fit': 'blocked', 'drawing': 'complete'})

    def test_legacy_checkpoint_can_close_with_a_staged_successor(self):
        calls = []
        original_policy = {'action': 'orchestrator_review',
            'reason': 'Review the saved legacy work before its next authorized step.', 'boundary': 'shared_boundary'}

        def provider(state, job, *_):
            calls.append(job['trigger'])
            if job['trigger'] == 'chat':
                return report(update(attained='progress'))
            if job['trigger'] == 'outcome_followup':
                return report(update())
            original = next(item for item in state['jobs'] if item['id'] == job['review_for'])
            if original['trigger'] == 'chat':
                return report(assignment(continues=original['id']),
                    disposition_handoff(state, job, 'record_next_action'), disposition('working'))
            return report(disposition_handoff(state, job, 'accept_result'), disposition())

        runtime = self.runtime(provider)
        runtime.submit('lamp', 'owner', 'Produce the saved legacy result.', outcome_key='design',
            on_completion=original_policy, effort_limit_seconds=120)
        state = self.wait_for(lambda s: len(s['jobs']) >= 4 and self.settled(s), seconds=8)
        self.assertEqual(calls, ['chat', 'completion_checkpoint', 'outcome_followup', 'completion_checkpoint'])
        self.assertTrue(all(job['status'] == 'complete' for job in state['jobs']))
        original, review, successor, final_review = state['jobs']
        self.assertEqual(original['on_completion'], original_policy)
        self.assertEqual(original['completion_handoff']['review_job_id'], review['id'])
        self.assertEqual(original['completion_handoff']['status'], 'reviewed')
        self.assertEqual(successor['parent'], review['id'])
        self.assertEqual(successor['effort_account_id'], original['effort_account_id'])
        self.assertEqual(final_review['review_for'], successor['id'])
