from copy import deepcopy

from fab_sync.web import coordination
from fab_sync.web.delivery_readiness import prioritize_deliveries, validate
from framework_fixture import aligned_fixture
import test_v3_reconciliation as reconciliation
import test_v3_stage1 as stage1


class DeliveryReadinessTests(stage1.WebFixture):
    owner = stage1.Stage1Tests.owner
    runtime = stage1.Stage1Tests.runtime
    coordination_plan = reconciliation.ReconciliationTests.coordination_plan
    gate = reconciliation.ReconciliationTests.gate

    def setUp(self):
        super().setUp()
        def seed(state):
            aligned_fixture(state)
            state['requirements'][0]['status'] = 'accepted'
        self.workspace.mutate('lamp', seed)
        evidence = self.project / 'artifacts/outcomes/design/proposal.txt'
        evidence.parent.mkdir(parents=True)
        evidence.write_text('Saved provisional design evidence.')

    def delivery(self):
        return {'milestone_key': 'first-built-result', 'milestone': 'First inspectable assembly',
                'owner_key': 'design', 'acceptance': ['Check the saved fit against the actual sample.'],
                'forecast_date': '2027-01-12', 'forecast_end_date': '2027-01-15',
                'budget': 'Existing stock and one approved sample', 'priorities': ['check', 'design'],
                'date_drivers': [{'outcome_key': 'design', 'activity': 'integrate',
                                  'reason': 'The measured sample determines the integration fit.',
                                  'need_by_date': '2027-01-11', 'next_check_date': '2027-01-08'}]}

    def save_plan(self, state, prerequisites=()):
        plan = self.coordination_plan(state, prerequisites)
        other = {**state, 'outcomes': {'design': state['outcomes']['check']}}
        plan['workstreams'] += self.coordination_plan(other)['workstreams']
        plan['delivery'] = self.delivery()
        coordination.apply_plan(state, plan, {'id': 'initial-plan', 'channel': 'orchestrator'})

    def test_scoped_prerequisite_leaves_independent_activities_ready(self):
        self.owner('design')
        self.owner('check')

        def seed(state):
            self.save_plan(state, [self.gate()])
            state['outcomes']['design']['workflow'] = {'revision': 1, 'activities': [
                {'key': 'integrate', 'title': 'Integrate the sample', 'status': 'blocked',
                 'depends_on': [], 'waiting_for': 'Actual sample measurement', 'references': []},
                {'key': 'prepare', 'title': 'Independent preparation', 'status': 'ready',
                 'depends_on': [], 'waiting_for': '', 'references': []},
            ]}

        self.workspace.mutate('lamp', seed)
        state = self.workspace.snapshot('lamp')
        view = state['delivery_readiness']
        check, design = view['rows']
        self.assertEqual([r['key'] for r in (check, design)], ['check', 'design'])
        self.assertEqual(view['plan']['owner_key'], 'design')
        self.assertEqual(view['plan']['milestone_key'], 'first-built-result')
        self.assertTrue(design['runnable'])
        self.assertEqual(design['status'], 'ready')
        self.assertEqual(design['inputs'], [])
        integration, preparation = design['activities']
        self.assertFalse(integration['runnable'])
        self.assertEqual(integration['inputs'][0]['request_id'], state['decisions'][0]['id'])
        self.assertEqual(integration['next_check_date'], '2027-01-08')
        self.assertTrue(preparation['runnable'])
        self.assertNotEqual(state['project_status']['state'], 'waiting')

    def test_legacy_plan_patch_preserves_delivery_metadata(self):
        self.owner('design')
        self.owner('check')
        self.workspace.mutate('lamp', self.save_plan)

        def patch(state):
            current = state['coordination_plan']
            update = coordination.expand_patch(state, {'expected_revision': current['revision'],
                'summary': 'Clarify the independent work already approved.', 'workstreams': [],
                'prerequisites': [], 'delivery': None})
            coordination.apply_plan(state, update, {'id': 'plan-patch', 'channel': 'orchestrator'})

        before = self.workspace.snapshot('lamp')['coordination_plan']['delivery']
        self.workspace.mutate('lamp', patch)
        state = self.workspace.snapshot('lamp')
        self.assertEqual(state['coordination_plan']['delivery'], before)
        self.assertEqual(state['jobs'], [])
        self.assertEqual(state['outcome_outbox'], [])
        for key, value, error in [('forecast_end_date', '2027-01-09', 'on or after'),
                                  ('priorities', ['check', 'check'], 'different')]:
            proposed = deepcopy(self.delivery())
            proposed[key] = value
            with self.assertRaisesRegex(ValueError, error):
                validate(proposed, {'check', 'design'})

    def test_ranked_saved_assignments_use_the_existing_execution_queue(self):
        self.owner('design')
        self.owner('check')
        self.workspace.mutate('lamp', self.save_plan)
        check_path = 'artifacts/outcomes/check/check.txt'
        evidence = self.project / check_path
        evidence.parent.mkdir(parents=True)
        evidence.write_text('Saved independent fit check.')
        starts = []

        def provider(state, job, emit, stop):
            key = job.get('outcome_key')
            if key:
                starts.append(key)
                refs = [stage1.reference(check_path)] if key == 'check' else None
                return stage1.report(stage1.update(refs=refs))
            if job['trigger'] == 'chat':
                plan = stage1.action('patch_plan', expected_revision=state['coordination_plan']['revision'],
                    summary='Dispatch approved work in delivery order.', workstreams=[], prerequisites=[],
                    delivery=self.delivery())
                return stage1.report(plan, stage1.assign('design'), stage1.assign('check'))
            return stage1.report(stage1.disposition())

        runtime = self.runtime(provider, max_sessions=1, max_project_sessions=1)
        runtime.submit('lamp', 'orchestrator', 'Dispatch these two authorized assignments.')
        self.wait_for(lambda state: len(starts) >= 2, seconds=8)
        self.assertEqual(starts[:2], ['check', 'design'])

    def test_ranking_preserves_slots_for_replies_and_safety_reviews(self):
        def item(key, trigger='outcome_followup', status='pending'):
            return {'id': key, 'outcome_key': key, 'trigger': trigger,
                    'status': status, 'communication_version': 1}
        rows = [item('design'), item('custody', 'coordination_recovery'), item('check'),
                item('workshop', 'workshop_reply'), item('running', status='delivered')]
        ranked = prioritize_deliveries({'delivery': self.delivery()}, rows)
        self.assertEqual([r['id'] for r in ranked], ['check', 'custody', 'design', 'workshop', 'running'])
