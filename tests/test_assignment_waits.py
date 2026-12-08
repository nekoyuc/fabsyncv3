"""A named return follows a saved bounded assignment through local continuations."""
import unittest

import test_owner_milestones as milestones
import test_v3_stage1 as stage1
from fab_sync.web.assignment_waits import active_return, bind_submitted_owner_waits
from fab_sync.web.completion import _owned_wait
from framework_fixture import aligned_fixture
from test_web import WebFixture


class AssignmentWaitBindingTests(unittest.TestCase):
    def test_alias_binds_only_the_current_assigners_delivery(self):
        assignment = {'id': 'new-delivery', 'outcome_key': 'design', 'parent': 'current',
                      'status': 'pending', 'trigger': 'outcome_followup'}
        other = {**assignment, 'id': 'old-delivery', 'parent': 'earlier'}
        state = {'outcome_outbox': [other, assignment], 'jobs': []}
        wait = {'wait_for': [{'kind': 'owner_return', 'id': 'submitted:design'}]}
        bound = bind_submitted_owner_waits(state, wait, 'current')
        self.assertEqual(bound['wait_for'][0]['id'], 'new-delivery')
        self.assertTrue(active_return(state, 'new-delivery'))
        with self.assertRaisesRegex(ValueError, 'exactly one assignment'):
            bind_submitted_owner_waits(state, wait, 'unknown')


class AssignmentWaitRuntimeTests(WebFixture):
    owner = stage1.Stage1Tests.owner
    runtime = stage1.Stage1Tests.runtime
    settled = stage1.Stage1Tests.settled
    install_later_fit_gate = milestones.OwnerMilestoneTests.install_later_fit_gate

    def test_named_bounded_return_survives_continuation_and_unrelated_fit_gate(self):
        def baseline(state):
            aligned_fixture(state)
            state['requirements'][0]['status'] = 'accepted'

        self.workspace.mutate('lamp', baseline)
        self.owner()
        self.install_later_fit_gate()
        output = self.project / stage1.reference()['target']
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text('Saved digital layout evidence.')
        calls = []

        def provider(state, job, *_):
            calls.append(job['trigger'])
            if job['trigger'] == 'owner_returns':
                messages = [state['owner_returns'][key] for key in job['return_message_ids']]
                self.assertEqual(len(messages), 1)
                returned = next(item for item in state['jobs'] if item['id'] == messages[0]['task_id'])
                self.assertEqual(returned['trigger'], 'local_continuation')
                self.assertTrue(_owned_wait(state, state['outcomes']['design']))
                return stage1.report(stage1.disposition())
            if job['channel'] == 'orchestrator':
                disposition = stage1.disposition('working')
                disposition['value']['wait_for'] = [{'kind': 'owner_return', 'id': 'submitted:design'}]
                return stage1.report(milestones.assignment(completion_scope='bounded_contribution'), disposition)
            if job['trigger'] == 'outcome_followup':
                blocked = milestones.activity('final-fit', 'Check the physical fit', 'blocked',
                                              waiting_for='Actual mounting offset is still outstanding.')
                return stage1.report(stage1.update(attained='progress'), milestones.workflow(0, blocked),
                                     stage1.action('continue', prompt='Finish the saved digital layout.'),
                                     status='active')
            return stage1.report(stage1.update(attained='progress'), headline='Digital layout finished')

        runtime = self.runtime(provider)
        runtime.submit('lamp', 'orchestrator', 'Assign an assessment and handle its named return.')
        state = self.wait_for(lambda s: len(s['jobs']) >= 4 and self.settled(s), seconds=12)
        runtime.check_communications('lamp')
        self.assertEqual(calls, ['chat', 'outcome_followup', 'local_continuation', 'owner_returns'])
        self.assertTrue(all(job['status'] == 'complete' for job in state['jobs']))
        self.assertEqual(state['coordination_plan']['prerequisites'][0]['status'], 'open')
