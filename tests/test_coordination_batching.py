"""Consolidation of saved orchestration repairs on the real V3 scheduler."""
from copy import deepcopy
from threading import Event
from unittest.mock import patch

import test_v3_stage1 as stage1
from test_web import WebFixture

from fab_sync.web import communications, coordination_batch, outcomes, requirement_amendments, scope
from fab_sync.web.v3_runtime import V3Runtime
from fab_sync.web.workspace import now


class CoordinationBatchingTests(WebFixture):
    def setUp(self):
        super().setUp()
        self.workspace.mutate('lamp', stage1.aligned_fixture)
        evidence = self.project / 'artifacts/outcomes/design/proposal.txt'
        evidence.parent.mkdir(parents=True)
        evidence.write_text('Saved project evidence for the fixture.')

    def runtime(self, provider):
        runtime = V3Runtime(self.workspace, provider)
        self.addCleanup(runtime.close)
        runtime.pause_project('lamp')
        return runtime

    def seed_input(self, runtime, name, trigger, *, already_held):
        source_id = 'source-' + name
        if trigger == 'communication_repair':
            delivery_id = 'communication-repair-' + source_id
        elif trigger == 'coordination_recovery':
            delivery_id = 'recovery:' + source_id
        else:
            delivery_id = 'delivery-' + name
        prompt = 'Inspect exact saved evidence for ' + name + '.'

        def stage(state):
            state['jobs'].append({'id': source_id, 'channel': 'orchestrator',
                'status': 'complete', 'trigger': 'communication_repair' if trigger == 'coordination_recovery' else 'chat',
                'created_at': now(), 'finished_at': now(), 'framework_revision': state['framework']['revision']})
            delivery = outcomes.stage(state, prompt, trigger=trigger, parent=source_id, identity=delivery_id)
            if trigger == 'coordination_recovery':
                alert = communications.attention(state, 'gap:' + source_id, 'No durable next action for ' + name + '.')
                alert.update(recovery_delivery_id=delivery_id, recovery_state='queued')
            elif trigger == 'communication_repair':
                state['jobs'][-1]['communication_repair_id'] = delivery_id
            return deepcopy(delivery)

        delivery = self.workspace.mutate('lamp', stage)
        if not already_held:
            return delivery, None

        # Create the individually delivered jobs that existed before batching.
        with patch('fab_sync.web.v3_runtime.coordination_batch.compact'):
            job = runtime.submit('lamp', 'orchestrator', prompt, trigger=trigger,
                                 parent=source_id, delivery_id=delivery_id)
        self.assertEqual(job['status'], 'held')

        def delivered(state):
            saved = next(row for row in state['outcome_outbox'] if row['id'] == delivery_id)
            saved.update(status='delivered', job_id=job['id'])

        self.workspace.mutate('lamp', delivered)
        return delivery, job

    def settled(self, state):
        return stage1.Stage1Tests.settled(self, state)

    def save_later_disposition(self, state):
        job = {'id': 'later-disposition', 'channel': 'orchestrator', 'status': 'complete',
               'trigger': 'decision_batch', 'created_at': now(), 'finished_at': now(),
               'framework_revision': state['framework']['revision']}
        state['jobs'].append(job)
        communications.finish(state, stage1.normalize(stage1.report(stage1.disposition()), job), job)

    def test_resume_runs_one_batch_and_keeps_workshop_delivery_separate(self):
        calls = []

        def provider(state, job, emit, stop):
            calls.append(deepcopy(job))
            return stage1.report(stage1.disposition())

        runtime = self.runtime(provider)
        recovery, recovery_job = self.seed_input(runtime, 'a', 'coordination_recovery', already_held=True)
        repair, repair_job = self.seed_input(runtime, 'b', 'communication_repair', already_held=True)
        newer, _ = self.seed_input(runtime, 'c', 'coordination_recovery', already_held=False)
        workshop, workshop_job = self.seed_input(runtime, 'workshop', 'workshop_reply', already_held=True)
        self.assertEqual(calls, [])

        runtime.resume_project('lamp')
        state = self.wait_for(self.settled, seconds=8)

        self.assertEqual(len(calls), 2)
        batches = [job for job in calls if job.get('coordination_inputs')]
        self.assertEqual(len(batches), 1)
        batch, = batches
        workshop_call, = (job for job in calls if job['id'] == workshop_job['id'])
        self.assertEqual(workshop_call['trigger'], 'workshop_reply')
        self.assertEqual(workshop_call['prompt'], workshop['prompt'])
        self.assertNotIn('coordination_inputs', workshop_call)
        self.assertEqual({(item['delivery_id'], item['source_task_id']) for item in batch['coordination_inputs']},
                         {(item['id'], item['parent']) for item in (recovery, repair, newer)})
        stored_jobs = {job['id']: job for job in state['jobs']}
        for original in (recovery_job, repair_job):
            if original['id'] != batch['id']:
                saved = stored_jobs[original['id']]
                self.assertEqual(saved['status'], 'cancelled')
                self.assertEqual(saved['coalesced_into'], batch['id'])
                self.assertEqual(saved['prompt'], original['prompt'])
                self.assertNotIn('started_at', saved)
        for delivery in (recovery, newer):
            self.assertEqual(state['communication_alerts']['gap:' + delivery['parent']]['status'], 'resolved')
        original_deliveries = {row['id']: row for row in state['outcome_outbox']}
        for delivery in (recovery, repair, newer, workshop):
            self.assertEqual(original_deliveries[delivery['id']]['prompt'], delivery['prompt'])

        runtime.check_communications('lamp')
        self.assertEqual(len(self.workspace.snapshot('lamp')['jobs']), len(state['jobs']))

    def test_new_repair_deliveries_are_batched_once_even_with_repeated_delivery_passes(self):
        calls = []

        def provider(state, job, emit, stop):
            calls.append(deepcopy(job))
            return stage1.report(stage1.disposition())

        runtime = self.runtime(provider)
        first, _ = self.seed_input(runtime, 'first', 'communication_repair', already_held=False)
        runtime._deliver_outcome_followups('lamp')
        later, _ = self.seed_input(runtime, 'later', 'coordination_recovery', already_held=False)
        for _ in range(2):
            runtime._deliver_outcome_followups('lamp')
        self.assertEqual(calls, [])

        runtime.resume_project('lamp')
        state = self.wait_for(self.settled, seconds=8)
        self.assertEqual(len(calls), 1)
        self.assertEqual({item['delivery_id'] for item in calls[0]['coordination_inputs']},
                         {first['id'], later['id']})
        self.assertFalse(any(job['status'] == 'failed' for job in state['jobs']))

    def test_late_return_stays_owned_by_a_separate_followup_after_model_start(self):
        calls = []
        first_started = Event()
        release_first = Event()

        def provider(state, job, emit, stop):
            calls.append(deepcopy(job))
            if len(calls) == 1:
                first_started.set()
                release_first.wait(8)
            return stage1.report(stage1.disposition())

        runtime = self.runtime(provider)
        self.addCleanup(release_first.set)
        early, _ = self.seed_input(runtime, 'early', 'communication_repair', already_held=False)
        runtime.resume_project('lamp')
        self.assertTrue(first_started.wait(4))

        later, _ = self.seed_input(runtime, 'late', 'coordination_recovery', already_held=False)
        return_id = 'return:late-owner'
        self.workspace.mutate('lamp', lambda state: communications.publish(state, return_id,
            task_id='late-owner', outcome_key='design', owner='Design owner', terminal_state='complete',
            summary='The late return adds a distinct obligation.', references=[stage1.reference()],
            review_delivery_id=later['id']))
        runtime._deliver_outcome_followups('lamp')
        running = next(job for job in self.workspace.snapshot('lamp')['jobs'] if job['id'] == calls[0]['id'])
        self.assertEqual({item['delivery_id'] for item in running['coordination_inputs']}, {early['id']})
        self.assertEqual(running['prompt'], calls[0]['prompt'])
        self.assertEqual(running['return_message_ids'], [])

        release_first.set()
        state = self.wait_for(self.settled, seconds=8)
        self.assertEqual(len(calls), 2)
        self.assertEqual({item['delivery_id'] for item in calls[1]['coordination_inputs']}, {later['id']})
        self.assertEqual(calls[1]['return_message_ids'], [return_id])
        self.assertEqual(state['owner_returns'][return_id]['assessed_by'], calls[1]['id'])

    def test_newer_valid_disposition_retires_fully_resolved_batch_before_a_model_turn(self):
        calls = []

        def provider(state, job, emit, stop):
            calls.append(job['id'])
            return stage1.report(stage1.disposition())

        runtime = self.runtime(provider)
        _, repair = self.seed_input(runtime, 'repair', 'communication_repair', already_held=True)
        _, recovery = self.seed_input(runtime, 'recovery', 'coordination_recovery', already_held=True)
        self.workspace.mutate('lamp', self.save_later_disposition)

        runtime.resume_project('lamp')
        state = self.wait_for(self.settled, seconds=8)
        self.assertEqual(calls, [])
        for job in state['jobs']:
            if job['id'] in {repair['id'], recovery['id']}:
                self.assertEqual(job['status'], 'cancelled')
                self.assertNotIn('started_at', job)

    def test_no_progress_leaves_exact_obligations_open_without_another_repair_turn(self):
        calls = []

        def provider(state, job, emit, stop):
            calls.append(job['id'])
            return stage1.report()

        runtime = self.runtime(provider)
        _, repair = self.seed_input(runtime, 'repair', 'communication_repair', already_held=True)
        recovery, _ = self.seed_input(runtime, 'recovery', 'coordination_recovery', already_held=True)

        runtime.resume_project('lamp')
        self.wait_for(self.settled, seconds=8)
        runtime.check_communications('lamp')
        state = self.wait_for(self.settled, seconds=8)

        self.assertEqual(calls, [repair['id']])
        batch = next(job for job in state['jobs'] if job['id'] == repair['id'])
        self.assertTrue(all(item['status'] == 'needs_attention' for item in batch['coordination_inputs']))
        for source in (recovery['parent'], batch['id']):
            alert = state['communication_alerts']['gap:' + source]
            self.assertEqual(alert['status'], 'open')
            self.assertEqual(alert['recovery_state'], 'blocked')
        self.assertEqual(len(state['outcome_outbox']), 2)

    def test_newer_owner_assignment_must_still_match_the_accepted_scope(self):
        runtime = self.runtime(lambda *_: self.fail('The fixture must stay paused.'))
        repair, job = self.seed_input(runtime, 'repair', 'communication_repair', already_held=True)
        state = self.workspace.state_snapshot('lamp')
        carrier = next(j for j in state['jobs'] if j['id'] == job['id'])
        carrier['status'] = 'queued'
        outcome = {'key': 'design', 'scope_revision': 1, 'goal_ids': [], 'requirement_ids': []}
        state['outcomes']['design'] = outcome
        owner = {'id': 'current-owner', 'status': 'queued', 'outcome_key': 'design', 'trigger': 'outcome_followup',
            'parent': repair['parent'], 'created_at': now(), 'framework_revision': state['framework']['revision'],
            'outcome_scope_revision': outcome['scope_revision'], 'requirement_tokens': requirement_amendments.bindings(state, outcome),
            'scope_binding': {'goals': {}, 'project': {'scope': 'A superseded boundary'}}}
        state['jobs'].append(owner)

        coordination_batch.prepare(state, carrier)
        self.assertEqual(carrier['status'], 'queued')

        owner['scope_binding'] = scope.binding(state, outcome)
        coordination_batch.prepare(state, carrier)
        self.assertEqual(carrier['status'], 'cancelled')
        self.assertIn(owner['id'], carrier['coordination_inputs'][0]['resolution'])

    def test_newer_project_disposition_cannot_discard_a_linked_unresolved_return(self):
        calls = []

        def provider(state, job, emit, stop):
            calls.append(deepcopy(job))
            return stage1.report(stage1.disposition())

        runtime = self.runtime(provider)
        settled, _ = self.seed_input(runtime, 'settled', 'communication_repair', already_held=True)
        outstanding, _ = self.seed_input(runtime, 'outstanding', 'coordination_recovery', already_held=True)
        return_id = 'return:owner-boundary'
        checkpoint_id = 'return:checkpoint-boundary'

        def record_newer_state(state):
            self.save_later_disposition(state)
            communications.publish(state, return_id, task_id='owner-boundary', outcome_key='design',
                owner='Design owner', terminal_state='complete', summary='A particular interface still needs a decision.',
                references=[stage1.reference()], review_delivery_id=outstanding['id']).update(status='needs_attention')
            communications.publish(state, checkpoint_id, task_id='checkpoint-boundary', outcome_key='design',
                owner='Design owner', terminal_state='complete', summary='A different checkpoint has its own delivery.',
                references=[stage1.reference()], review_delivery_id='completion-checkpoint-delivery').update(status='needs_attention')

        self.workspace.mutate('lamp', record_newer_state)

        runtime.resume_project('lamp')
        state = self.wait_for(self.settled, seconds=8)

        self.assertEqual(len(calls), 1)
        batch, = calls
        inputs = {item['delivery_id']: item for item in batch['coordination_inputs']}
        self.assertEqual(inputs[settled['id']]['status'], 'settled')
        self.assertIn(outstanding['id'], batch['prompt'])
        self.assertNotIn(settled['id'], batch['prompt'])
        self.assertEqual(batch['return_message_ids'], [return_id])
        self.assertEqual(state['owner_returns'][return_id]['status'], 'assessed')
        self.assertEqual(state['owner_returns'][checkpoint_id]['status'], 'needs_attention')

