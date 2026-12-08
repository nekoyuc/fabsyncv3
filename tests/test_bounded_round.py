from copy import deepcopy

from fab_sync.web import communications
from framework_fixture import aligned_fixture
import test_owner_milestones as milestones
import test_v3_stage1 as stage1


class BoundedRoundTests(stage1.WebFixture):
    owner = stage1.Stage1Tests.owner
    runtime = stage1.Stage1Tests.runtime
    settled = stage1.Stage1Tests.settled
    install_later_fit_gate = milestones.OwnerMilestoneTests.install_later_fit_gate

    def setUp(self):
        super().setUp()

        def seed(state):
            aligned_fixture(state)
            state['requirements'][0]['status'] = 'accepted'

        self.workspace.mutate('lamp', seed)
        self.owner()
        evidence = self.project / stage1.reference()['target']
        evidence.parent.mkdir(parents=True)
        evidence.write_text('Saved digital result from a bounded contribution.')

    def test_working_round_follows_terminal_bounded_chain_despite_unrelated_activity_wait(self):
        self.install_later_fit_gate()

        def workflow(state):
            state['outcomes']['design']['workflow'] = {'revision': 1, 'activities': [
                milestones.activity('final-fit', 'Final physical fit', 'blocked', waiting_for='Workshop offset'),
            ]}

        self.workspace.mutate('lamp', workflow)
        calls = []

        def provider(state, job, *_):
            trigger = job['trigger']
            calls.append(trigger)
            if trigger == 'chat':
                return stage1.report(milestones.assignment(completion_scope='bounded_contribution'),
                                     stage1.disposition('working'))
            if trigger == 'outcome_followup':
                return stage1.report(stage1.update(attained='progress'),
                    stage1.action('continue', prompt='Finish checking the records in this bounded contribution.'),
                    status='active')
            if trigger == 'local_continuation':
                return stage1.report(stage1.update(attained='progress'))
            self.assertEqual(trigger, 'bounded_round')
            final = next(j for j in state['jobs'] if j['trigger'] == 'local_continuation')
            self.assertIn(final['id'], job['prompt'])
            return stage1.report(stage1.request_scope_decision(), status='needs_input')

        runtime = self.runtime(provider)
        origin = runtime.submit('lamp', 'orchestrator', 'Assign a check independent of the physical fit wait.')
        self.wait_for(lambda state: len(state['jobs']) >= 4 and self.settled(state), seconds=8)
        for _ in range(2):
            self.workspace.mutate('lamp', communications.reconcile)
            runtime.check_communications('lamp')
        state = self.workspace.state_snapshot('lamp')
        self.assertEqual(calls, ['chat', 'outcome_followup', 'local_continuation', 'bounded_round'])
        round_notices = [d for d in state['outcome_outbox'] if d['trigger'] == 'bounded_round']
        self.assertEqual([d['id'] for d in round_notices], ['bounded-round-' + origin['id']])
        self.assertEqual(state['coordination_plan']['prerequisites'][0]['status'], 'open')

    def test_existing_wait_control_or_followup_prevents_round_wake(self):
        source = {'id': 'coordinator', 'channel': 'orchestrator', 'status': 'complete'}
        owner = {'id': 'contribution', 'channel': 'owner', 'outcome_key': 'design', 'status': 'complete',
                 'trigger': 'outcome_followup', 'parent': source['id'], 'communication_version': 1,
                 'completion_scope': 'bounded_contribution', 'started_at': '2027-01-12T00:00:00+00:00',
                 'completion_result': {'references': []}}
        base = {'app_version': 3, 'jobs': [source, owner],
                'coordination_disposition': {'state': 'working', 'job_id': source['id'], 'wait_for': []}}
        scenarios = (
            {'coordination_disposition': {'state': 'waiting', 'job_id': source['id'], 'wait_for': []}},
            {'coordination_disposition': {'state': 'working', 'job_id': source['id'],
                                          'wait_for': [{'kind': 'external_return', 'id': 'operator'}]}},
            {'project_control': {'last_action': 'pause'}},
            {'project_control': {'last_action': 'stop'}},
            {'is_example': True},
            {'communication_control': {'resume_required': True}},
            {'coordination_disposition': {**base['coordination_disposition'], 'framework_revision': 1},
             'framework': {'revision': 2}},
            {'coordination_disposition': {**base['coordination_disposition'],
                                          'requirement_tokens': {'old': 'stale'}}},
            {'outcome_outbox': [{'id': 'other', 'status': 'pending'}]},
            {'outcome_outbox': [{'id': 'existing', 'status': 'delivered',
                                 'trigger': 'outcome_issue', 'parent': owner['id']}]},
        )
        for override in scenarios:
            with self.subTest(override=override):
                state = deepcopy({**base, **override})
                self.assertIsNone(communications.reconcile_bounded_round(state))
                self.assertFalse(any(d.get('trigger') == 'bounded_round' for d in state.get('outcome_outbox', [])))

    def test_empty_round_review_leaves_one_notice_without_another_model_turn(self):
        calls = []

        def provider(state, job, *_):
            calls.append(job['trigger'])
            if job['trigger'] == 'chat':
                return stage1.report(milestones.assignment(completion_scope='bounded_contribution'),
                                     stage1.disposition('working'))
            if job['trigger'] == 'outcome_followup':
                return stage1.report(stage1.update(attained='progress'))
            return stage1.report()

        runtime = self.runtime(provider)
        runtime.submit('lamp', 'orchestrator', 'Run one bounded digital check.')
        self.wait_for(lambda state: len(state['jobs']) >= 3 and self.settled(state), seconds=8)
        state = self.workspace.state_snapshot('lamp')
        review = next(j for j in state['jobs'] if j['trigger'] == 'bounded_round')
        self.assertEqual(calls, ['chat', 'outcome_followup', 'bounded_round'])
        self.assertEqual(state['communication_alerts']['gap:' + review['id']]['status'], 'open')
